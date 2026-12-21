# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    'name': 'Databases SaaS Autoconnect',
    'summary': 'Configurable OAuth2 single sign-on callback and remote OAuth user '
               'propagation for the Databases application',
    'version': '20.0.1.0.0',
    'category': 'Services/Databases',
    'author': 'Complete contributors',
    'website': 'https://github.com/volkantasci/complete',
    'license': 'AGPL-3',
    'depends': [
        'databases',
    ],
    'data': [
        'views/res_config_settings_views.xml',
    ],
    'application': False,
    'installable': True,
}
