# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from . import controllers, models  # pdis-bridge


def _pos_restaurant_preparation_display_post_init(env):  # pdis-bridge
    menu = env.ref('pos_enterprise.menu_point_kitchen_display_root', raise_if_not_found=False)
    if menu and not menu.active:  # pdis-bridge
        menu.write({'active': True})  # pdis-bridge
    env['pos.config']._init_preparation_display_data()  # pdis-bridge
