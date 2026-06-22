# Docker Containers

## Definition

A container is a lightweight, isolated unit that packages an application together
with its dependencies so it runs the same way across environments.

## How to use Docker

- First, write a Dockerfile describing your image layers.
- Then, build the image and run it as a container.
- Finally, configure volumes and networks for persistence and connectivity.

## Caveats

- Caution: do not store secrets in image layers; they remain in the history.
- Avoid running containers as root; drop privileges where possible.

## Evidence

- Measured results show containerized deployments cut environment-related failures
  substantially compared with bare-metal provisioning.
