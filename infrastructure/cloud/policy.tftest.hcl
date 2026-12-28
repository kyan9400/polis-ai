mock_provider "yandex" {}
variables {
  environment       = "stage"
  network_id        = "test-vpc"
  folder_id         = "test-folder"
  subnets           = { "ru-central1-a" = "sub-a", "ru-central1-b" = "sub-b", "ru-central1-d" = "sub-d" }
  security_group_id = "test-sg"
  cluster_sa        = "control"
  node_sa           = "node"
  backup_sa         = "backup"
  cluster_key       = "key1"
  backup_key        = "key2"
  bucket            = "test-polis-backups"
  k8s_version       = "1.33"
}
run "private_cluster" {
  command = plan
  assert {
    condition     = !yandex_kubernetes_cluster.polis.master[0].public_ip && length(yandex_kubernetes_node_group.pool) == 3 && alltrue([for pool in yandex_kubernetes_node_group.pool : !pool.instance_template[0].network_interface[0].nat])
    error_message = "Публичные адреса или неполный набор зон."
  }
  assert {
    condition     = yandex_storage_bucket.archive.versioning[0].enabled && !yandex_storage_bucket.archive.force_destroy && !one(yandex_storage_bucket.archive.anonymous_access_flags).read
    error_message = "Нарушена защита резервных копий."
  }
}
run "reject_shared_account" {
  command = plan
  variables { node_sa = "control" }
  expect_failures = [yandex_kubernetes_cluster.polis]
}
run "production" {
  command = plan
  variables { environment = "prod" }
  assert {
    condition     = alltrue([for pool in yandex_kubernetes_node_group.pool : pool.scale_policy[0].auto_scale[0].max == 4])
    error_message = "Неверный предел масштабирования."
  }
}
