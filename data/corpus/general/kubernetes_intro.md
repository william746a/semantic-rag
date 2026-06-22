# Kubernetes Basics

## Definition

Kubernetes is a container orchestration system that automates deploying, scaling,
and managing containerized applications across a cluster of machines.

## How to deploy an app

- First, write a Deployment manifest describing the desired pods.
- Then, apply it with kubectl apply -f deployment.yaml.
- Finally, expose it with a Service so traffic can reach the pods.

## Caveats

- Caution: setting no resource limits lets one pod starve the whole node.
- Avoid storing state in pods; they are ephemeral and can be rescheduled.
