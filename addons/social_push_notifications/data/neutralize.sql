-- Copyright 2026 Complete contributors
-- SPDX-License-Identifier: AGPL-3.0-only
-- Remove locally generated push credentials and their subscriptions when a database is neutralized.
DELETE FROM ir_config_parameter
 WHERE key IN ('social_push_notifications.vapid_public_key', 'social_push_notifications.vapid_private_key');
DELETE FROM website_visitor_push_subscription;
