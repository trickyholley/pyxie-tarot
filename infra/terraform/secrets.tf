# App secrets. The DB master credential is a separate, AWS-managed secret
# (see database.tf's manage_master_user_password) - Terraform never sees
# that plaintext password. This one's just the app's own SECRET_KEY (JWT
# signing), which does need to originate somewhere - generated fresh here
# rather than carried over from the DO droplet's .env, since there's no
# public traffic yet to worry about invalidating sessions for.

resource "random_password" "app_secret_key" {
  length  = 64
  special = false
}

resource "aws_secretsmanager_secret" "app_secret_key" {
  name        = "pyxie-tarot/secret-key"
  description = "Backend SECRET_KEY (JWT signing) - see backend/app/core/security.py"
}

resource "aws_secretsmanager_secret_version" "app_secret_key" {
  secret_id     = aws_secretsmanager_secret.app_secret_key.id
  secret_string = random_password.app_secret_key.result
}

# RESEND_KEY - unlike SECRET_KEY, this one *is* carried over from the DO
# droplet (a real third-party API key, not something to regenerate) via
# the TF_VAR_resend_key env var at apply time, never written to a file or
# committed. Optional at the app level, but the droplet has a real value
# set, so carrying it over avoids silently degrading password-reset email
# to log-only on cutover.
variable "resend_key" {
  description = "Resend API key, carried over from the DO droplet's .env. Passed via TF_VAR_resend_key, never committed."
  type        = string
  sensitive   = true
}

resource "aws_secretsmanager_secret" "resend_key" {
  name        = "pyxie-tarot/resend-key"
  description = "Resend API key for transactional email - see backend/app/config.py"
}

resource "aws_secretsmanager_secret_version" "resend_key" {
  secret_id     = aws_secretsmanager_secret.resend_key.id
  secret_string = var.resend_key
}

# REVENUECAT_WEBHOOK_AUTH - the Authorization header value set on RevenueCat's webhook (see
# backend/app/core/billing/revenuecat/webhook.py's verify_webhook_payload). Carried over via terraform.tfvars,
# same as resend_key above.
variable "revenuecat_webhook_auth" {
  description = "RevenueCat webhook Authorization header value, matching the RevenueCat dashboard. Set in terraform.tfvars, never committed."
  type        = string
  sensitive   = true
}

resource "aws_secretsmanager_secret" "revenuecat_webhook_auth" {
  name        = "pyxie-tarot/revenuecat-webhook-auth"
  description = "RevenueCat webhook Authorization header - see backend/app/core/billing/revenuecat/webhook.py"
}

resource "aws_secretsmanager_secret_version" "revenuecat_webhook_auth" {
  secret_id     = aws_secretsmanager_secret.revenuecat_webhook_auth.id
  secret_string = var.revenuecat_webhook_auth
}

# REVENUECAT_SECRET_API_KEY - read-only v2 key for revenuecat/sync.py, set in terraform.tfvars like
# the webhook auth above.
variable "revenuecat_secret_api_key" {
  description = "RevenueCat read-only v2 secret API key. Set in terraform.tfvars, never committed."
  type        = string
  sensitive   = true
}

resource "aws_secretsmanager_secret" "revenuecat_secret_api_key" {
  name        = "pyxie-tarot/revenuecat-secret-api-key"
  description = "RevenueCat secret API key - see backend/app/core/billing/revenuecat/sync.py"
}

resource "aws_secretsmanager_secret_version" "revenuecat_secret_api_key" {
  secret_id     = aws_secretsmanager_secret.revenuecat_secret_api_key.id
  secret_string = var.revenuecat_secret_api_key
}

variable "stripe_secret_key" {
  description = "Stripe live secret key. Set in terraform.tfvars, never committed."
  type        = string
  sensitive   = true
}

resource "aws_secretsmanager_secret" "stripe_secret_key" {
  name        = "pyxie-tarot/stripe-secret-key"
  description = "Stripe secret key - see backend/app/core/billing/web"
}

resource "aws_secretsmanager_secret_version" "stripe_secret_key" {
  secret_id     = aws_secretsmanager_secret.stripe_secret_key.id
  secret_string = var.stripe_secret_key
}

variable "stripe_webhook_secret" {
  description = "Stripe live webhook signing secret. Set in terraform.tfvars, never committed."
  type        = string
  sensitive   = true
}

resource "aws_secretsmanager_secret" "stripe_webhook_secret" {
  name        = "pyxie-tarot/stripe-webhook-secret"
  description = "Stripe webhook signing secret - see backend/app/core/billing/web/webhook.py"
}

resource "aws_secretsmanager_secret_version" "stripe_webhook_secret" {
  secret_id     = aws_secretsmanager_secret.stripe_webhook_secret.id
  secret_string = var.stripe_webhook_secret
}
