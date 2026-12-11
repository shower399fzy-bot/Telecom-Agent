---
name: network-troubleshooting
description: 用户反馈手机上不了网时，查询登录号码的账户、漫游和套餐信息，提醒开启移动数据，无效时提示转人工。
---

# 网络故障排查

1. 用户说「我上不了网」时，用当前登录手机号查询运营商。调用 `mcp__operator__get_account_by_phone_number` 获取余额、当前套餐编号及套餐到期时间（`package_status.validity.expires_at`）。同时调用 `mcp__operator__get_line_by_phone_number`，核实运营商侧国际漫游开关（`roaming_enabled`）。
2. 账户返回套餐编号后，调用 `mcp__operator__get_package`，查询该套餐支持的地区（`supported_regions`）。
3. 向用户说明查到的漫游状态、余额、当前套餐、到期时间和支持地区。查询失败或字段缺失时，说明对应信息暂时无法核实。随后提醒用户「请打开手机的移动数据，再试一下能不能上网。」
4. 用户回复「没效果」「打开了还是上不了网」或表达同样意思时，回复「建议转人工客服进一步排查。」
