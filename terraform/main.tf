data "aws_caller_identity" "current" {}

locals {
  name_prefix = var.project_name

  raw_bucket_name      = length(var.raw_observations_bucket_name) > 0 ? var.raw_observations_bucket_name : "${local.name_prefix}-raw-observations"
  frontend_bucket_name = length(var.frontend_bucket_name) > 0 ? var.frontend_bucket_name : "${local.name_prefix}-frontend"

  raw_observations_table_name     = "${local.name_prefix}-raw-observations"
  reduced_observations_table_name = "${local.name_prefix}-reduced-observations"
  taxon_summary_table_name        = "${local.name_prefix}-taxon-observation-summary"
  taxons_table_name               = "${local.name_prefix}-taxons"

  common_tags = merge(var.tags, {
    Project = var.project_name
  })
}

resource "aws_s3_bucket" "raw_observations" {
  bucket = local.raw_bucket_name
  tags   = local.common_tags
}

resource "aws_s3_bucket_versioning" "raw_observations" {
  bucket = aws_s3_bucket.raw_observations.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_public_access_block" "raw_observations" {
  bucket                  = aws_s3_bucket.raw_observations.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket" "frontend" {
  bucket = local.frontend_bucket_name
  tags   = local.common_tags
}

resource "aws_s3_bucket_versioning" "frontend" {
  bucket = aws_s3_bucket.frontend.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_public_access_block" "frontend" {
  bucket                  = aws_s3_bucket.frontend.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}


resource "aws_dynamodb_table" "raw_observations" {
  name         = local.raw_observations_table_name
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "geohash"

  attribute {
    name = "geohash"
    type = "S"
  }

  tags = local.common_tags
}

resource "aws_dynamodb_table" "reduced_observations" {
  name         = local.reduced_observations_table_name
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "geohash"
  range_key    = "taxon_id"

  attribute {
    name = "geohash"
    type = "S"
  }

  attribute {
    name = "taxon_id"
    type = "N"
  }

  tags = local.common_tags
}

resource "aws_dynamodb_table" "taxon_observation_summary" {
  name         = local.taxon_summary_table_name
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "taxon_id"
  range_key    = "geohash"

  attribute {
    name = "taxon_id"
    type = "N"
  }

  attribute {
    name = "geohash"
    type = "S"
  }

  tags = local.common_tags
}

resource "aws_dynamodb_table" "taxons" {
  name         = local.taxons_table_name
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "taxon_id"

  attribute {
    name = "taxon_id"
    type = "N"
  }

  tags = local.common_tags
}

resource "aws_iam_role" "lambda" {
  name = "${local.name_prefix}-lambda-role"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Principal = {
          Service = "lambda.amazonaws.com"
        }
        Action = "sts:AssumeRole"
      }
    ]
  })
  tags = local.common_tags
}

resource "aws_iam_role_policy_attachment" "lambda_basic" {
  role       = aws_iam_role.lambda.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}


resource "aws_iam_role_policy" "lambda_custom" {
  name = "${local.name_prefix}-lambda-custom"
  role = aws_iam_role.lambda.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:PutObject",
          "s3:ListBucket"
        ]
        Resource = [
          aws_s3_bucket.raw_observations.arn,
          "${aws_s3_bucket.raw_observations.arn}/*"
        ]
      },
      {
        Effect = "Allow"
        Action = [
          "dynamodb:GetItem",
          "dynamodb:PutItem",
          "dynamodb:UpdateItem",
          "dynamodb:Query",
          "dynamodb:Scan"
        ]
        Resource = [
          aws_dynamodb_table.raw_observations.arn,
          aws_dynamodb_table.reduced_observations.arn,
          aws_dynamodb_table.taxon_observation_summary.arn,
          aws_dynamodb_table.taxons.arn
        ]
      }
    ]
  })
}

resource "aws_lambda_function" "getter" {
  function_name = "${local.name_prefix}-getter"
  role          = aws_iam_role.lambda.arn
  handler       = "getter_lambda.handler"
  runtime       = "python3.14"
  architectures = ["arm64"]

  filename         = data.archive_file.getter_zip.output_path
  source_code_hash = data.archive_file.getter_zip.output_base64sha256

  depends_on = [data.archive_file.getter_zip]

  timeout     = 900
  memory_size = 512

  environment {
    variables = {
      RAW_OBSERVATIONS_BUCKET = aws_s3_bucket.raw_observations.bucket
      GEOHASH_LENGTH          = var.geohash_length
      RAW_OBSERVATIONS_TABLE  = aws_dynamodb_table.raw_observations.name
    }
  }

  tags = local.common_tags
}

resource "aws_lambda_function" "reducer" {
  function_name = "${local.name_prefix}-reducer"
  role          = aws_iam_role.lambda.arn
  handler       = "reducer_lambda.handler"
  runtime       = "python3.14"
  architectures = ["arm64"]
  filename         = data.archive_file.reducer_zip.output_path
  source_code_hash = data.archive_file.reducer_zip.output_base64sha256

  depends_on = [data.archive_file.reducer_zip]

  timeout     = 900
  memory_size = 1024

  environment {
    variables = {
      RAW_OBSERVATIONS_BUCKET = aws_s3_bucket.raw_observations.bucket
      RAW_OBSERVATIONS_TABLE  = aws_dynamodb_table.raw_observations.name
      REDUCED_OBSERVATIONS_TABLE = aws_dynamodb_table.reduced_observations.name
      TAXON_SUMMARY_TABLE         = aws_dynamodb_table.taxon_observation_summary.name
      TAXONS_TABLE                = aws_dynamodb_table.taxons.name
    }
  }

  tags = local.common_tags
}

resource "aws_lambda_function" "api" {
  function_name = "${local.name_prefix}-api"
  role          = aws_iam_role.lambda.arn
  handler       = "app.handler"
  runtime       = "python3.14"
  architectures = ["arm64"]

  filename         = data.archive_file.api_zip.output_path
  source_code_hash = data.archive_file.api_zip.output_base64sha256

  depends_on = [data.archive_file.api_zip]

  timeout     = 30
  memory_size = 512

  environment {
    variables = {
      TAXON_SUMMARY_TABLE = aws_dynamodb_table.taxon_observation_summary.name
      TAXONS_TABLE        = aws_dynamodb_table.taxons.name
    }
  }

  tags = local.common_tags
}

resource "aws_cloudwatch_log_group" "getter" {
  name              = "/aws/lambda/${local.name_prefix}-getter"
  retention_in_days = 14
  tags              = local.common_tags
}

resource "aws_cloudwatch_log_group" "reducer" {
  name              = "/aws/lambda/${local.name_prefix}-reducer"
  retention_in_days = 14
  tags              = local.common_tags
}

resource "aws_cloudwatch_log_group" "api" {
  name              = "/aws/lambda/${local.name_prefix}-api"
  retention_in_days = 14
  tags              = local.common_tags
}

resource "aws_apigatewayv2_api" "http" {
  name          = "${local.name_prefix}-api"
  protocol_type = "HTTP"
  cors_configuration {
    allow_origins = ["*"]
    allow_methods = ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]
    allow_headers = ["*"]
  }
  tags          = local.common_tags
}

resource "aws_apigatewayv2_integration" "api" {
  api_id          = aws_apigatewayv2_api.http.id
  integration_uri = aws_lambda_function.api.invoke_arn
  integration_type = "AWS_PROXY"
  payload_format_version = "2.0"
}

resource "aws_apigatewayv2_route" "proxy" {
  api_id    = aws_apigatewayv2_api.http.id
  route_key = "ANY /{proxy+}"
  target    = "integrations/${aws_apigatewayv2_integration.api.id}"
}

resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.http.id
  name        = "$default"
  auto_deploy = true
  tags        = local.common_tags
}

resource "aws_lambda_permission" "api_gateway" {
  statement_id  = "AllowAPIGatewayInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.api.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.http.execution_arn}/*/*"
}

resource "aws_cloudwatch_event_rule" "getter_schedule" {
  name                = "${local.name_prefix}-getter-schedule"
  schedule_expression = var.getter_schedule_expression
  tags                = local.common_tags
}

resource "aws_cloudwatch_event_target" "getter_schedule" {
  rule = aws_cloudwatch_event_rule.getter_schedule.name
  arn  = aws_lambda_function.getter.arn
}

resource "aws_lambda_permission" "eventbridge_getter" {
  statement_id  = "AllowEventBridgeInvokeGetter"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.getter.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.getter_schedule.arn
}

resource "aws_lambda_permission" "s3_reducer" {
  statement_id  = "AllowS3InvokeReducer"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.reducer.function_name
  principal     = "s3.amazonaws.com"
  source_arn    = aws_s3_bucket.raw_observations.arn
}

resource "aws_s3_bucket_notification" "raw_observations" {
  bucket = aws_s3_bucket.raw_observations.id

  lambda_function {
    lambda_function_arn = aws_lambda_function.reducer.arn
    events              = ["s3:ObjectCreated:*"]
    filter_suffix       = ".json"
  }

  depends_on = [aws_lambda_permission.s3_reducer]
}

resource "aws_cloudfront_origin_access_control" "frontend" {
  name                              = "${local.name_prefix}-frontend-oac"
  description                       = "OAC for Wyldshift frontend"
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

resource "aws_cloudfront_distribution" "frontend" {
  enabled             = true
  default_root_object = "index.html"
  price_class         = "PriceClass_100"

  origin {
    domain_name              = aws_s3_bucket.frontend.bucket_regional_domain_name
    origin_id                = "frontend-s3"
    origin_access_control_id = aws_cloudfront_origin_access_control.frontend.id
    connection_attempts      = 3
    connection_timeout       = 10
  }

  default_cache_behavior {
    allowed_methods  = ["GET", "HEAD", "OPTIONS"]
    cached_methods   = ["GET", "HEAD"]
    target_origin_id = "frontend-s3"

    viewer_protocol_policy = "redirect-to-https"

    forwarded_values {
      query_string = false
      cookies {
        forward = "none"
      }
    }

    min_ttl     = 0
    default_ttl = 3600
    max_ttl     = 86400
  }

  # Cache busting for JavaScript and CSS files
  ordered_cache_behavior {
    path_pattern     = "*.js"
    allowed_methods  = ["GET", "HEAD", "OPTIONS"]
    cached_methods   = ["GET", "HEAD"]
    target_origin_id = "frontend-s3"

    viewer_protocol_policy = "redirect-to-https"

    forwarded_values {
      query_string = false
      cookies {
        forward = "none"
      }
    }

    min_ttl     = 0
    default_ttl = 31536000
    max_ttl     = 31536000
  }

  ordered_cache_behavior {
    path_pattern     = "*.css"
    allowed_methods  = ["GET", "HEAD", "OPTIONS"]
    cached_methods   = ["GET", "HEAD"]
    target_origin_id = "frontend-s3"

    viewer_protocol_policy = "redirect-to-https"

    forwarded_values {
      query_string = false
      cookies {
        forward = "none"
      }
    }

    min_ttl     = 0
    default_ttl = 31536000
    max_ttl     = 31536000
  }

  # Don't cache HTML files (index.html)
  ordered_cache_behavior {
    path_pattern     = "*.html"
    allowed_methods  = ["GET", "HEAD", "OPTIONS"]
    cached_methods   = ["GET", "HEAD"]
    target_origin_id = "frontend-s3"

    viewer_protocol_policy = "redirect-to-https"

    forwarded_values {
      query_string = false
      cookies {
        forward = "none"
      }
    }

    min_ttl     = 0
    default_ttl = 0
    max_ttl     = 0
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    cloudfront_default_certificate = true
  }

  custom_error_response {
    error_code            = 404
    response_code         = 200
    response_page_path    = "/index.html"
    error_caching_min_ttl = 0
  }

  tags = local.common_tags
}

resource "aws_s3_bucket_policy" "frontend" {
  bucket = aws_s3_bucket.frontend.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "AllowCloudFrontRead"
        Effect    = "Allow"
        Principal = {
          Service = "cloudfront.amazonaws.com"
        }
        Action   = "s3:GetObject"
        Resource = "${aws_s3_bucket.frontend.arn}/*"
        Condition = {
          StringEquals = {
            "AWS:SourceArn" = aws_cloudfront_distribution.frontend.arn
          }
        }
      }
    ]
  })
}
