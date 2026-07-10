package main

import (
	"context"
	"flag"
	"fmt"
	"log"
	"os"
	"strconv"
	"time"

	autoscalingv2 "k8s.io/api/autoscaling/v2"
	corev1 "k8s.io/api/core/v1"
	"k8s.io/apimachinery/pkg/api/resource"
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"k8s.io/client-go/kubernetes"
	"k8s.io/client-go/rest"
	"k8s.io/client-go/tools/clientcmd"
	metricsv1beta1 "k8s.io/metrics/pkg/client/clientset/versioned"
)

// Config holds runtime configuration for the scaler.
type Config struct {
	Namespace         string
	DeploymentName    string
	HPAName           string
	MinReplicas       int32
	MaxReplicas       int32
	CPUThresholdPct   int64
	ScaleDownCooldown time.Duration
	PollInterval      time.Duration
	Kubeconfig        string
}

func configFromEnv() Config {
	parseInt32 := func(key string, def int32) int32 {
		v := os.Getenv(key)
		if v == "" {
			return def
		}
		n, err := strconv.ParseInt(v, 10, 32)
		if err != nil {
			log.Printf("WARN: invalid %s=%q, using default %d", key, v, def)
			return def
		}
		return int32(n)
	}
	parseInt64 := func(key string, def int64) int64 {
		v := os.Getenv(key)
		if v == "" {
			return def
		}
		n, err := strconv.ParseInt(v, 10, 64)
		if err != nil {
			log.Printf("WARN: invalid %s=%q, using default %d", key, v, def)
			return def
		}
		return n
	}
	parseDur := func(key string, def time.Duration) time.Duration {
		v := os.Getenv(key)
		if v == "" {
			return def
		}
		d, err := time.ParseDuration(v)
		if err != nil {
			log.Printf("WARN: invalid %s=%q, using default %s", key, v, def)
			return def
		}
		return d
	}
	ns := os.Getenv("NAMESPACE")
	if ns == "" {
		ns = "ishanya"
	}
	dep := os.Getenv("DEPLOYMENT_NAME")
	if dep == "" {
		dep = "backend"
	}
	hpa := os.Getenv("HPA_NAME")
	if hpa == "" {
		hpa = "backend-hpa"
	}
	return Config{
		Namespace:         ns,
		DeploymentName:    dep,
		HPAName:           hpa,
		MinReplicas:       parseInt32("MIN_REPLICAS", 2),
		MaxReplicas:       parseInt32("MAX_REPLICAS", 10),
		CPUThresholdPct:   parseInt64("CPU_THRESHOLD_PCT", 70),
		ScaleDownCooldown: parseDur("SCALE_DOWN_COOLDOWN", 3*time.Minute),
		PollInterval:      parseDur("POLL_INTERVAL", 30*time.Second),
		Kubeconfig:        os.Getenv("KUBECONFIG"),
	}
}

// Scaler orchestrates autoscaling decisions.
type Scaler struct {
	cfg           Config
	k8s           *kubernetes.Clientset
	metrics       *metricsv1beta1.Clientset
	lastScaleDown time.Time
}

func buildClients(cfg Config) (*kubernetes.Clientset, *metricsv1beta1.Clientset, error) {
	var restCfg *rest.Config
	var err error

	if cfg.Kubeconfig != "" {
		restCfg, err = clientcmd.BuildConfigFromFlags("", cfg.Kubeconfig)
	} else {
		restCfg, err = rest.InClusterConfig()
	}
	if err != nil {
		return nil, nil, fmt.Errorf("build rest config: %w", err)
	}

	k8sClient, err := kubernetes.NewForConfig(restCfg)
	if err != nil {
		return nil, nil, fmt.Errorf("build k8s client: %w", err)
	}
	metricsClient, err := metricsv1beta1.NewForConfig(restCfg)
	if err != nil {
		return nil, nil, fmt.Errorf("build metrics client: %w", err)
	}
	return k8sClient, metricsClient, nil
}

// avgCPUMillicores returns average CPU usage across pods belonging to the deployment.
func (s *Scaler) avgCPUMillicores(ctx context.Context) (int64, int, error) {
	podMetrics, err := s.metrics.MetricsV1beta1().
		PodMetricses(s.cfg.Namespace).
		List(ctx, metav1.ListOptions{
			LabelSelector: fmt.Sprintf("app=%s", s.cfg.DeploymentName),
		})
	if err != nil {
		return 0, 0, fmt.Errorf("list pod metrics: %w", err)
	}
	if len(podMetrics.Items) == 0 {
		return 0, 0, nil
	}
	var total int64
	for _, pm := range podMetrics.Items {
		for _, c := range pm.Containers {
			total += c.Usage.Cpu().MilliValue()
		}
	}
	return total / int64(len(podMetrics.Items)), len(podMetrics.Items), nil
}

// podCPULimit reads the CPU limit from the deployment's first container.
func (s *Scaler) podCPULimit(ctx context.Context) (int64, error) {
	deploy, err := s.k8s.AppsV1().
		Deployments(s.cfg.Namespace).
		Get(ctx, s.cfg.DeploymentName, metav1.GetOptions{})
	if err != nil {
		return 0, fmt.Errorf("get deployment: %w", err)
	}
	containers := deploy.Spec.Template.Spec.Containers
	if len(containers) == 0 {
		return 0, fmt.Errorf("no containers in deployment %s", s.cfg.DeploymentName)
	}
	limit := containers[0].Resources.Limits[corev1.ResourceCPU]
	if limit.IsZero() {
		return resource.MustParse("500m").MilliValue(), nil
	}
	return limit.MilliValue(), nil
}

// ensureHPA creates the HPA if it does not already exist.
func (s *Scaler) ensureHPA(ctx context.Context) error {
	_, err := s.k8s.AutoscalingV2().
		HorizontalPodAutoscalers(s.cfg.Namespace).
		Get(ctx, s.cfg.HPAName, metav1.GetOptions{})
	if err == nil {
		return nil
	}
	utilPct := int32(s.cfg.CPUThresholdPct)
	hpa := &autoscalingv2.HorizontalPodAutoscaler{
		ObjectMeta: metav1.ObjectMeta{
			Name:      s.cfg.HPAName,
			Namespace: s.cfg.Namespace,
			Labels:    map[string]string{"managed-by": "go-scaler", "app": s.cfg.DeploymentName},
		},
		Spec: autoscalingv2.HorizontalPodAutoscalerSpec{
			ScaleTargetRef: autoscalingv2.CrossVersionObjectReference{
				APIVersion: "apps/v1",
				Kind:       "Deployment",
				Name:       s.cfg.DeploymentName,
			},
			MinReplicas: &s.cfg.MinReplicas,
			MaxReplicas: s.cfg.MaxReplicas,
			Metrics: []autoscalingv2.MetricSpec{{
				Type: autoscalingv2.ResourceMetricSourceType,
				Resource: &autoscalingv2.ResourceMetricSource{
					Name: corev1.ResourceCPU,
					Target: autoscalingv2.MetricTarget{
						Type:               autoscalingv2.UtilizationMetricType,
						AverageUtilization: &utilPct,
					},
				},
			}},
		},
	}
	_, err = s.k8s.AutoscalingV2().
		HorizontalPodAutoscalers(s.cfg.Namespace).
		Create(ctx, hpa, metav1.CreateOptions{})
	if err != nil {
		return fmt.Errorf("create HPA: %w", err)
	}
	log.Printf("INFO: created HPA %s/%s", s.cfg.Namespace, s.cfg.HPAName)
	return nil
}

func (s *Scaler) adjustHPA(ctx context.Context, min, max int32) error {
	hpa, err := s.k8s.AutoscalingV2().
		HorizontalPodAutoscalers(s.cfg.Namespace).
		Get(ctx, s.cfg.HPAName, metav1.GetOptions{})
	if err != nil {
		return fmt.Errorf("get HPA: %w", err)
	}
	hpa.Spec.MinReplicas = &min
	hpa.Spec.MaxReplicas = max
	_, err = s.k8s.AutoscalingV2().
		HorizontalPodAutoscalers(s.cfg.Namespace).
		Update(ctx, hpa, metav1.UpdateOptions{})
	if err != nil {
		return fmt.Errorf("update HPA: %w", err)
	}
	log.Printf("INFO: HPA updated → minReplicas=%d maxReplicas=%d", min, max)
	return nil
}

func (s *Scaler) tick(ctx context.Context) {
	cpuLimit, err := s.podCPULimit(ctx)
	if err != nil {
		log.Printf("ERROR: %v", err)
		return
	}
	avgCPU, podCount, err := s.avgCPUMillicores(ctx)
	if err != nil {
		log.Printf("ERROR: %v", err)
		return
	}
	if podCount == 0 {
		log.Println("WARN: no pods found, skipping tick")
		return
	}
	usagePct := (avgCPU * 100) / cpuLimit
	log.Printf("INFO: pods=%d avgCPU=%dm/%dm (%d%%)", podCount, avgCPU, cpuLimit, usagePct)

	// Scale up: nudge minReplicas upward when hot
	if usagePct >= s.cfg.CPUThresholdPct {
		newMin := s.cfg.MinReplicas + 1
		if newMin > s.cfg.MaxReplicas {
			newMin = s.cfg.MaxReplicas
		}
		if newMin != s.cfg.MinReplicas {
			log.Printf("INFO: scale-up → minReplicas %d→%d", s.cfg.MinReplicas, newMin)
			s.cfg.MinReplicas = newMin
			_ = s.adjustHPA(ctx, s.cfg.MinReplicas, s.cfg.MaxReplicas)
		}
		return
	}

	// Scale down: only after cooldown and when very quiet
	if usagePct < s.cfg.CPUThresholdPct/2 {
		if time.Since(s.lastScaleDown) < s.cfg.ScaleDownCooldown {
			remaining := s.cfg.ScaleDownCooldown - time.Since(s.lastScaleDown)
			log.Printf("INFO: scale-down suppressed (cooldown %s remaining)", remaining.Round(time.Second))
			return
		}
		newMin := s.cfg.MinReplicas - 1
		if newMin < 2 {
			newMin = 2
		}
		if newMin != s.cfg.MinReplicas {
			log.Printf("INFO: scale-down → minReplicas %d→%d", s.cfg.MinReplicas, newMin)
			s.cfg.MinReplicas = newMin
			_ = s.adjustHPA(ctx, s.cfg.MinReplicas, s.cfg.MaxReplicas)
			s.lastScaleDown = time.Now()
		}
	}
}

func main() {
	flag.Parse()
	log.SetFlags(log.Ldate | log.Ltime | log.Lshortfile)

	cfg := configFromEnv()
	log.Printf("INFO: go-scaler starting | ns=%s deploy=%s hpa=%s poll=%s",
		cfg.Namespace, cfg.DeploymentName, cfg.HPAName, cfg.PollInterval)

	k8sClient, metricsClient, err := buildClients(cfg)
	if err != nil {
		log.Fatalf("FATAL: %v", err)
	}

	s := &Scaler{cfg: cfg, k8s: k8sClient, metrics: metricsClient}
	ctx := context.Background()

	if err := s.ensureHPA(ctx); err != nil {
		log.Printf("WARN: ensureHPA: %v (will retry next tick)", err)
	}

	ticker := time.NewTicker(cfg.PollInterval)
	defer ticker.Stop()
	for range ticker.C {
		s.tick(ctx)
	}
}
