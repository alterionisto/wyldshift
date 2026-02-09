locals {
  getter_source_dir = "${path.module}/../lambdas/getter"
  reducer_source_dir = "${path.module}/../lambdas/reducer"
  backend_source_dir = "${path.module}/../lambdas/backend"
  build_dir = "${path.module}/../build"
}

resource "null_resource" "build_getter_lambda" {

  triggers = {
    # Rebuild if any Python files or requirements change
    getter_files = join(",", [
      for file in sort(concat(
        try(tolist(fileset(local.getter_source_dir, "*.py")), []),
        try(tolist(fileset(local.getter_source_dir, "requirements.txt")), [])
      )) : filesha256("${local.getter_source_dir}/${file}")
    ])
  }

  provisioner "local-exec" {
    command = <<-EOT
      set -e
      VENV_DIR="${local.build_dir}/venv_getter"
      BUILD_DIR="${local.build_dir}/getter_build"
      rm -rf "$BUILD_DIR" "$VENV_DIR"
      mkdir -p "$BUILD_DIR"
      python3.14 -m venv "$VENV_DIR"
      "$VENV_DIR/bin/pip" install -r "${local.getter_source_dir}/requirements.txt" --platform manylinux2014_aarch64 --only-binary=:all: -t "$BUILD_DIR" --upgrade --quiet
      cp "${local.getter_source_dir}"/*.py "$BUILD_DIR/"
      cp "${local.getter_source_dir}/__init__.py" "$BUILD_DIR/" 2>/dev/null || true
    EOT
    interpreter = ["/bin/bash", "-c"]
  }
}

data "archive_file" "getter_zip" {
  type        = "zip"
  source_dir  = "${local.build_dir}/getter_build"
  output_path = "${local.build_dir}/getter.zip"

  depends_on = [null_resource.build_getter_lambda]
}

resource "null_resource" "build_reducer_lambda" {

  triggers = {
    reducer_files = join(",", [
      for file in sort(concat(
        try(tolist(fileset(local.reducer_source_dir, "*.py")), []),
        try(tolist(fileset(local.reducer_source_dir, "requirements.txt")), [])
      )) : filesha256("${local.reducer_source_dir}/${file}")
    ])
  }

  provisioner "local-exec" {
    command = <<-EOT
      set -e
      VENV_DIR="${local.build_dir}/venv_reducer"
      BUILD_DIR="${local.build_dir}/reducer_build"
      rm -rf "$BUILD_DIR" "$VENV_DIR"
      mkdir -p "$BUILD_DIR"
      python3.14 -m venv "$VENV_DIR"
      "$VENV_DIR/bin/pip" install -r "${local.reducer_source_dir}/requirements.txt" --platform manylinux2014_aarch64 --only-binary=:all: -t "$BUILD_DIR" --upgrade --quiet
      cp "${local.reducer_source_dir}"/*.py "$BUILD_DIR/"
      cp "${local.reducer_source_dir}/__init__.py" "$BUILD_DIR/" 2>/dev/null || true
    EOT
    interpreter = ["/bin/bash", "-c"]
  }
}

data "archive_file" "reducer_zip" {
  type        = "zip"
  source_dir  = "${local.build_dir}/reducer_build"
  output_path = "${local.build_dir}/reducer.zip"

  depends_on = [null_resource.build_reducer_lambda]
}

resource "null_resource" "build_api_lambda" {

  triggers = {
    api_files = join(",", [
      for file in sort(concat(
        try(tolist(fileset(local.backend_source_dir, "*.py")), []),
        try(tolist(fileset(local.backend_source_dir, "requirements.txt")), [])
      )) : filesha256("${local.backend_source_dir}/${file}")
    ])
  }

  provisioner "local-exec" {
    command = <<-EOT
      set -e
      VENV_DIR="${local.build_dir}/venv_api"
      BUILD_DIR="${local.build_dir}/api_build"
      rm -rf "$BUILD_DIR" "$VENV_DIR"
      mkdir -p "$BUILD_DIR"
      python3.14 -m venv "$VENV_DIR"
      "$VENV_DIR/bin/pip" install -r "${local.backend_source_dir}/requirements.txt" --platform manylinux2014_aarch64 --only-binary=:all: -t "$BUILD_DIR" --upgrade --quiet
      cp "${local.backend_source_dir}"/*.py "$BUILD_DIR/"
    EOT
    interpreter = ["/bin/bash", "-c"]
  }
}

data "archive_file" "api_zip" {
  type        = "zip"
  source_dir  = "${local.build_dir}/api_build"
  output_path = "${local.build_dir}/api.zip"

  depends_on = [null_resource.build_api_lambda]
}
