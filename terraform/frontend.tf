resource "null_resource" "build_frontend" {
  triggers = {
    frontend_files = join(",", sort(concat(
      try(tolist(fileset("${path.module}/../frontend/src", "**/*.js")), []),
      try(tolist(fileset("${path.module}/../frontend/src", "**/*.css")), []),
      try(tolist(fileset("${path.module}/../frontend/public", "*.html")), []),
      try(tolist(fileset("${path.module}/../frontend", "package.json")), [])
    )))
  }

  provisioner "local-exec" {
    command = <<-EOT
      set -e
      cd "${path.module}/../frontend"
      
      echo "Installing frontend dependencies..."
      npm install --quiet --legacy-peer-deps 2>/dev/null || npm install --legacy-peer-deps
      
      echo "Building React app..."
      npm run build
      
      echo "Frontend build complete!"
    EOT
    interpreter = ["/bin/bash", "-c"]
  }
}

resource "null_resource" "inject_api_config" {
  triggers = {
    api_endpoint = aws_apigatewayv2_api.http.api_endpoint
  }

  provisioner "local-exec" {
    command = <<-EOT
      set -e
      
      BUILD_DIR="${path.module}/../frontend/build"
      CONFIG_FILE="$BUILD_DIR/config.js"
      
      if [ ! -d "$BUILD_DIR" ]; then
        echo "Warning: Build directory not found. Skipping config injection."
        exit 0
      fi
      
      # Inject API URL into config.js
      cat > "$CONFIG_FILE" << 'EOF'
window.__WYLDSHIFT_CONFIG__ = {
  apiUrl: '${aws_apigatewayv2_api.http.api_endpoint}',
};
EOF
    EOT
    interpreter = ["/bin/bash", "-c"]
  }

  depends_on = [null_resource.build_frontend]
}

resource "null_resource" "upload_frontend" {
  provisioner "local-exec" {
    command = <<-EOT
      set -e
      
      BUILD_DIR="${path.module}/../frontend/build"
      
      if [ ! -d "$BUILD_DIR" ]; then
        echo "Error: Build directory not found at $BUILD_DIR"
        exit 1
      fi
      
      echo "Uploading frontend files to S3..."
      aws s3 sync "$BUILD_DIR" "s3://${aws_s3_bucket.frontend.id}/" \
        --delete \
        --exclude "index.html" \
        --exclude "config.js"
      
      # Set no-cache for index.html and config.js
      aws s3 cp "$BUILD_DIR/index.html" "s3://${aws_s3_bucket.frontend.id}/index.html" \
        --cache-control "public, max-age=0, must-revalidate" \
        --content-type "text/html" \
        --metadata-directive REPLACE
        
      aws s3 cp "$BUILD_DIR/config.js" "s3://${aws_s3_bucket.frontend.id}/config.js" \
        --cache-control "public, max-age=0, must-revalidate" \
        --content-type "application/javascript" \
        --metadata-directive REPLACE
      
      echo "Upload complete!"
    EOT
    interpreter = ["/bin/bash", "-c"]
  }

  depends_on = [null_resource.inject_api_config]
}


