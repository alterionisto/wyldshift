output "raw_observations_bucket_name" {
  value       = aws_s3_bucket.raw_observations.bucket
  description = "S3 bucket for raw iNaturalist observations."
}

output "frontend_bucket_name" {
  value       = aws_s3_bucket.frontend.bucket
  description = "S3 bucket for the frontend build output."
}

output "cloudfront_domain_name" {
  value       = aws_cloudfront_distribution.frontend.domain_name
  description = "CloudFront domain for the frontend."
}

output "raw_observations_table_name" {
  value       = aws_dynamodb_table.raw_observations.name
  description = "DynamoDB table for raw observations."
}

output "reduced_observations_table_name" {
  value       = aws_dynamodb_table.reduced_observations.name
  description = "DynamoDB table for reduced observations."
}

output "taxon_summary_table_name" {
  value       = aws_dynamodb_table.taxon_observation_summary.name
  description = "DynamoDB table for taxon observation summary."
}

output "taxons_table_name" {
  value       = aws_dynamodb_table.taxons.name
  description = "DynamoDB table for taxons."
}

output "api_url" {
  value       = aws_apigatewayv2_api.http.api_endpoint
  description = "API Gateway URL."
}
