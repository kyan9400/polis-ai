variable "environment" {
  type = string
  validation {
    condition     = contains(["stage", "prod"], var.environment)
    error_message = "Укажите stage или prod."
  }
}
variable "folder_id" { type = string }
variable "network_id" { type = string }
variable "security_group_id" { type = string }
variable "subnets" {
  type = map(string)
  validation {
    condition     = length(var.subnets) == 3 && length(distinct(values(var.subnets))) == 3 && alltrue([for k, v in var.subnets : contains(["ru-central1-a", "ru-central1-b", "ru-central1-d"], k) && length(v) > 0])
    error_message = "Нужны три отдельные подсети в зонах a, b и d."
  }
}
variable "cluster_sa" { type = string }
variable "node_sa" { type = string }
variable "backup_sa" { type = string }
variable "cluster_key" { type = string }
variable "backup_key" { type = string }
variable "bucket" { type = string }
variable "k8s_version" {
  type = string
  validation {
    condition     = can(regex("^1[.][0-9]{2}$", var.k8s_version))
    error_message = "Версия Kubernetes задаётся в формате 1.XX."
  }
}
locals {
  name   = "polis-${var.environment}"
  labels = { project = "polis", environment = var.environment }
}
resource "yandex_kubernetes_cluster" "polis" {
  name                    = local.name
  labels                  = local.labels
  network_id              = var.network_id
  service_account_id      = var.cluster_sa
  node_service_account_id = var.node_sa
  network_policy_provider = "CALICO"
  release_channel         = "STABLE"
  kms_provider { key_id = var.cluster_key }
  master {
    public_ip          = false
    version            = var.k8s_version
    security_group_ids = [var.security_group_id]
    regional {
      region = "ru-central1"
      dynamic "location" {
        for_each = var.subnets
        content {
          zone      = location.key
          subnet_id = location.value
        }
      }
    }
    maintenance_policy { auto_upgrade = false }
  }
  lifecycle {
    prevent_destroy = true
    precondition {
      condition     = length(distinct([var.cluster_sa, var.node_sa, var.backup_sa])) == 3 && var.cluster_key != var.backup_key
      error_message = "Разделите учётные записи служб и ключи защиты копий и кластера."
    }
  }
}

resource "yandex_kubernetes_node_group" "pool" {
  for_each   = var.subnets
  cluster_id = yandex_kubernetes_cluster.polis.id
  name       = "${local.name}-${each.key}"
  labels     = local.labels
  version    = var.k8s_version
  allocation_policy {
    location { zone = each.key }
  }
  instance_template {
    platform_id = "standard-v3"
    resources {
      cores  = 4
      memory = 8
    }
    boot_disk {
      type = "network-ssd"
      size = 64
    }
    network_interface {
      subnet_ids         = [each.value]
      security_group_ids = [var.security_group_id]
      nat                = false
    }
  }
  scale_policy {
    auto_scale {
      min     = 1
      initial = 1
      max     = var.environment == "prod" ? 4 : 2
    }
  }
  deploy_policy {
    max_expansion   = 1
    max_unavailable = 0
  }
  maintenance_policy {
    auto_upgrade = false
    auto_repair  = true
  }
}

resource "yandex_storage_bucket" "archive" {
  folder_id     = var.folder_id
  bucket        = var.bucket
  force_destroy = false
  versioning { enabled = true }
  anonymous_access_flags {
    read        = false
    list        = false
    config_read = false
  }
  server_side_encryption_configuration {
    rule {
      apply_server_side_encryption_by_default {
        sse_algorithm     = "aws:kms"
        kms_master_key_id = var.backup_key
      }
    }
  }
  lifecycle { prevent_destroy = true }
}

resource "yandex_storage_bucket_iam_binding" "writer" {
  bucket  = yandex_storage_bucket.archive.bucket
  role    = "storage.editor"
  members = ["serviceAccount:${var.backup_sa}"]
}

output "cluster_id" { value = yandex_kubernetes_cluster.polis.id }
output "repository" { value = "s3:https://storage.yandexcloud.net/${yandex_storage_bucket.archive.bucket}/${local.name}" }
