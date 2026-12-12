"""User-facing city time zones and motion presets."""


DEFAULT_CITY = "北京时间（UTC+8）"
CITY_TIMEZONES = {
    DEFAULT_CITY: "Asia/Shanghai",
    "香港（UTC+8）": "Asia/Hong_Kong",
    "台北（UTC+8）": "Asia/Taipei",
    "东京（UTC+9）": "Asia/Tokyo",
    "首尔（UTC+9）": "Asia/Seoul",
    "新加坡（UTC+8）": "Asia/Singapore",
    "曼谷（UTC+7）": "Asia/Bangkok",
    "雅加达（UTC+7）": "Asia/Jakarta",
    "新德里（UTC+5:30）": "Asia/Kolkata",
    "加德满都（UTC+5:45）": "Asia/Kathmandu",
    "迪拜（UTC+4）": "Asia/Dubai",
    "悉尼（UTC+10 / +11）": "Australia/Sydney",
    "墨尔本（UTC+10 / +11）": "Australia/Melbourne",
    "布里斯班（UTC+10）": "Australia/Brisbane",
    "阿德莱德（UTC+9:30 / +10:30）": "Australia/Adelaide",
    "奥克兰（UTC+12 / +13）": "Pacific/Auckland",
    "伦敦（UTC+0 / +1）": "Europe/London",
    "巴黎（UTC+1 / +2）": "Europe/Paris",
    "柏林（UTC+1 / +2）": "Europe/Berlin",
    "罗马（UTC+1 / +2）": "Europe/Rome",
    "莫斯科（UTC+3）": "Europe/Moscow",
    "伊斯坦布尔（UTC+3）": "Europe/Istanbul",
    "开罗（UTC+2 / +3）": "Africa/Cairo",
    "约翰内斯堡（UTC+2）": "Africa/Johannesburg",
    "内罗毕（UTC+3）": "Africa/Nairobi",
    "纽约（UTC-5 / -4）": "America/New_York",
    "多伦多（UTC-5 / -4）": "America/Toronto",
    "芝加哥（UTC-6 / -5）": "America/Chicago",
    "丹佛（UTC-7 / -6）": "America/Denver",
    "洛杉矶（UTC-8 / -7）": "America/Los_Angeles",
    "温哥华（UTC-8 / -7）": "America/Vancouver",
    "墨西哥城（UTC-6）": "America/Mexico_City",
    "圣保罗（UTC-3）": "America/Sao_Paulo",
    "布宜诺斯艾利斯（UTC-3）": "America/Argentina/Buenos_Aires",
    "檀香山（UTC-10）": "Pacific/Honolulu",
    "协调世界时（UTC+0）": "Etc/UTC",
}

DEFAULT_SPEED_MODE = "步行"
SPEED_PRESETS = {"步行": 5.0, "骑行": 15.0, "驾车": 50.0}


def timezone_label(key: str) -> str:
    return next((label for label, zone in CITY_TIMEZONES.items() if zone == key), f"UTC{key}")
