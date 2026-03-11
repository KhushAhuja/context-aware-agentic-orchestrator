# Kubernetes Architecture Overview

Kubernetes (K8s) is an open-source container orchestration platform designed to automate the deployment, scaling, and management of containerized applications. Originally developed by Google and now maintained by the Cloud Native Computing Foundation (CNCF), Kubernetes has become the de facto standard for container orchestration.

## Core Components

### Control Plane

The control plane is responsible for managing the overall state of the cluster. It makes global decisions about the cluster, such as scheduling workloads and responding to cluster events.

#### API Server (kube-apiserver)

The API server is the front end of the Kubernetes control plane. It exposes the Kubernetes API, which serves as the primary interface for all cluster operations. All communication between components goes through the API server. It validates and processes RESTful requests, updates the corresponding objects in etcd, and serves as the gateway for all administrative tasks.

The API server supports multiple API versions and provides extensibility through Custom Resource Definitions (CRDs) and aggregated API servers. It implements admission controllers that can modify or validate requests before they are persisted.

#### etcd

etcd is a consistent and highly-available key-value store used as the backing store for all cluster data. It stores the complete cluster state, including node information, pod specifications, ConfigMaps, Secrets, and service accounts. etcd uses the Raft consensus algorithm to ensure data consistency across the cluster.

Best practices for etcd include running it on dedicated hardware, implementing regular backups, and configuring appropriate resource limits. The recommended cluster size is either 3 or 5 members for high availability while maintaining consensus performance.

#### Scheduler (kube-scheduler)

The scheduler watches for newly created Pods with no assigned node and selects a node for them to run on. It considers factors such as individual and collective resource requirements, hardware/software/policy constraints, affinity and anti-affinity specifications, data locality, inter-workload interference, and deadlines.

The scheduling process involves two phases: filtering and scoring. During filtering, the scheduler finds the set of nodes where it is feasible to schedule the Pod. During scoring, the scheduler ranks the remaining nodes to find the most suitable placement.

#### Controller Manager (kube-controller-manager)

The controller manager runs controller processes. Each controller is a separate process but to reduce complexity, they are all compiled into a single binary and run in a single process. Key controllers include:

- Node Controller: Responsible for noticing and responding when nodes go down
- Job Controller: Watches for Job objects that represent one-off tasks, then creates Pods to run those tasks
- EndpointSlice Controller: Populates EndpointSlice objects to provide a link between Services and Pods
- ServiceAccount Controller: Creates default ServiceAccounts for new namespaces

### Worker Nodes

Worker nodes are the machines that run containerized applications. Each node contains the services necessary to run Pods and is managed by the control plane.

#### kubelet

The kubelet is an agent that runs on each worker node. Its primary responsibility is ensuring that containers are running in a Pod. The kubelet takes a set of PodSpecs and ensures that the containers described in those PodSpecs are running and healthy.

The kubelet communicates with the container runtime through the Container Runtime Interface (CRI). It reports node status and resource usage back to the API server, manages volume mounting, and handles container health checks (liveness, readiness, and startup probes).

#### kube-proxy

kube-proxy is a network proxy that runs on each node and implements part of the Kubernetes Service concept. It maintains network rules on nodes that allow network communication to Pods from inside or outside the cluster. kube-proxy uses the operating system packet filtering layer (iptables or IPVS) if available.

#### Container Runtime

The container runtime is the software responsible for running containers. Kubernetes supports several container runtimes through the Container Runtime Interface (CRI), including containerd, CRI-O, and any implementation of the Kubernetes CRI.

## Key Concepts

### Pods

A Pod is the smallest deployable unit in Kubernetes. It represents a single instance of a running process in the cluster. Pods can contain one or more containers that share storage and network resources. Containers within a Pod share the same network namespace, meaning they can communicate via localhost.

Pod lifecycle phases include Pending, Running, Succeeded, Failed, and Unknown. Kubernetes uses probes to determine Pod health: liveness probes determine if a container is running, readiness probes determine if a container is ready to accept traffic, and startup probes determine if a container application has started.

### Services

A Service is an abstraction that defines a logical set of Pods and a policy by which to access them. Services enable loose coupling between dependent Pods. The set of Pods targeted by a Service is usually determined by a label selector.

Service types include ClusterIP (default, exposes the Service on a cluster-internal IP), NodePort (exposes the Service on each Node's IP at a static port), LoadBalancer (exposes the Service externally using a cloud provider's load balancer), and ExternalName (maps the Service to a DNS name).

### Deployments

A Deployment provides declarative updates to Pods and ReplicaSets. You describe a desired state in a Deployment, and the Deployment Controller changes the actual state to the desired state at a controlled rate. Deployments support rolling updates, rollbacks, scaling, and pausing/resuming.

### ConfigMaps and Secrets

ConfigMaps allow you to decouple configuration artifacts from container images. They store non-confidential data in key-value pairs. Secrets are similar to ConfigMaps but are specifically intended to hold sensitive data such as passwords, OAuth tokens, and SSH keys. Secrets are base64-encoded and can be mounted as volumes or exposed as environment variables.

### Namespaces

Namespaces provide a mechanism for isolating groups of resources within a single cluster. They are intended for use in environments with many users spread across multiple teams, or projects. Resource names need to be unique within a namespace, but not across namespaces. Namespaces cannot be nested inside one another.

### Persistent Volumes

The PersistentVolume (PV) subsystem provides an API for users and administrators that abstracts details of how storage is provided from how it is consumed. PersistentVolumeClaims (PVCs) are requests for storage by a user, similar to how Pods consume node resources. Storage classes allow administrators to describe the classes of storage they offer.

## Networking Model

Kubernetes networking addresses four concerns: container-to-container communications within a Pod (solved by the Pod network namespace), Pod-to-Pod communications (solved by the CNI plugin), Pod-to-Service communications (solved by kube-proxy and Services), and external-to-Service communications (solved by Ingress controllers and LoadBalancer Services).

The Kubernetes networking model requires that every Pod gets its own IP address, Pods on any node can communicate with all other Pods without NAT, and agents on a node can communicate with all Pods on that node.

## Resource Management

Kubernetes provides mechanisms for managing compute resources through resource requests and limits. Requests define the minimum amount of resources a container needs, while limits define the maximum. The scheduler uses requests to decide which node to place a Pod on, while the kubelet enforces limits.

Quality of Service (QoS) classes are assigned to Pods based on their resource configurations: Guaranteed (requests equal limits for all containers), Burstable (at least one container has a request or limit), and BestEffort (no requests or limits are set). QoS classes affect Pod eviction priority when nodes are under resource pressure.
