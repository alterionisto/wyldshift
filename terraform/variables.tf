variable "aws_region" {
  type        = string
  description = "AWS region for all resources."
}

variable "project_name" {
  type        = string
  description = "Project name used for resource naming."
  default     = "wyldshift"
}

variable "raw_observations_bucket_name" {
  type        = string
  description = "Optional explicit name for the raw observations S3 bucket."
  default     = ""
}

variable "frontend_bucket_name" {
  type        = string
  description = "Optional explicit name for the frontend S3 bucket."
  default     = ""
}

variable "tags" {
  type        = map(string)
  description = "Tags applied to all resources."
  default     = {}
}

variable "geohash_length" {
  type        = number
  description = "Geohash length used for grouping observations."
  default     = 4
}

variable "getter_schedule_expression" {
  type        = string
  description = "EventBridge schedule for Getter Lambda."
  default     = "rate(12 hours)"
}

variable "getter_lambda_package_path" {
  type        = string
  description = "Path to Getter Lambda deployment package zip."
  default     = "build/getter.zip"
}

variable "reducer_lambda_package_path" {
  type        = string
  description = "Path to Reducer Lambda deployment package zip."
  default     = "build/reducer.zip"
}

variable "api_lambda_package_path" {
  type        = string
  description = "Path to API Lambda deployment package zip."
  default     = "build/api.zip"
}
