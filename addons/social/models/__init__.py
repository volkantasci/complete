# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

# social_post_template must load before social_post (mixin inheritance order)
from . import (  # noqa: I001
    digest_digest,
    livechat_extensions,
    res_config_settings,
    social_account,
    social_media,
    social_post_image,
    social_post_template,
    social_post,
    social_live_post,
    social_stream,
    social_stream_post,
    utm_campaign,
)
