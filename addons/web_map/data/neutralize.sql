-- Clear optional map provider token during database neutralization
DELETE FROM ir_config_parameter WHERE key = 'web_enterprise.token_map_box';
