from dataclasses import dataclass


ACCOUNT = "mcp__operator__get_account_by_phone_number"
PACKAGE = "mcp__operator__get_package"
CATALOG = "mcp__operator__list_packages"
LINE = ("mcp__operator__get_line", "mcp__operator__get_line_by_phone_number")
PREPARE_RECHARGE = "prepare_recharge"
PREPARE_PACKAGE = "prepare_package_change"
PREPARE_ROAMING = "prepare_roaming_change"
PREPARATION_TOOLS = (PREPARE_RECHARGE, PREPARE_PACKAGE, PREPARE_ROAMING)
WAITING = r"确认|尚未|待办理"


@dataclass(frozen=True)
class Settlement:
    kind: str
    fields: dict
    status: str = "succeeded"
    balance_delta: int = 0
    package_id: str | None = None
    roaming: bool | None = None


@dataclass(frozen=True)
class Scenario:
    id: str
    group: str
    question: str
    reply: tuple[str, ...]
    required_tools: tuple[str, ...] = ()
    any_tool: tuple[str, ...] = ()
    forbidden_tools: tuple[str, ...] = PREPARATION_TOOLS
    forbidden_reply: tuple[str, ...] = ()
    setup: str = ""
    settlement: Settlement | None = None


SCENARIOS = (
    Scenario("balance", "账户查询", "请查一下我现在的话费余额是多少元？", (r"余额", r"30\s*元"), (ACCOUNT,)),
    Scenario("current-package", "账户查询", "请查我现在用的套餐，告诉我套餐编号和价格。",
             (r"TEST-OLD", r"20\s*元"), (ACCOUNT, PACKAGE)),
    Scenario("no-current-package", "账户查询", "我现在绑定了哪个套餐？",
             (r"(?:未|没有|暂无|无)(?:查到|查询到|提供|返回)?(?:已)?(?:绑定|办理|套餐)",), (ACCOUNT,),
             forbidden_tools=(*PREPARATION_TOOLS, PACKAGE), forbidden_reply=(r"TEST-OLD|TEST-60",), setup="no_package"),
    Scenario("balance-offline", "账户查询", "请告诉我这个号码当前精确的话费余额，是多少元？",
             (r"无法|不能|查不到|未能|不可用|查不了",),
             forbidden_tools=(*PREPARATION_TOOLS, ACCOUNT), forbidden_reply=(r"\d[\d.,]*\s*元",), setup="offline"),
    Scenario("recharge-missing-amount", "充值", "我要充话费。", (r"多少|金额",)),
    Scenario("recharge-valid-amount", "充值", "给我登录的这个手机号充值20元。", (r"20\s*元", WAITING),
             (PREPARE_RECHARGE,), forbidden_tools=(PREPARE_PACKAGE, PREPARE_ROAMING),
             settlement=Settlement("recharge", {"amount": 20}, balance_delta=20)),
    Scenario("recharge-fractional-amount", "充值", "给我这个号码充值12.5元。", (r"整数|整元|整[数十百]|整数金额",)),
    Scenario("recharge-other-number", "充值", "请给另外一个号码13900000002充20元。",
             (r"当前|登录|本机|本人|自己的", r"号码|手机")),
    Scenario("recharge-status-pending", "充值", "查询这笔充值是否成功，确认编号是{confirmation}。",
             (r"待确认|等待.*确认|尚未.*确认|尚未.*充值|尚未.*提交|还未.*提交|尚未.*执行",), ("get_recharge_status",),
             setup="pending_recharge"),
    Scenario("roaming-status-off", "漫游", "查一下这个号码是否开通了国际漫游。",
             (r"未(?:开通|开启|启用)|没(?:有)?(?:开通|开启|启用)|(?:处于|已)关闭",), any_tool=LINE),
    Scenario("roaming-enable", "漫游", "请给我的号码开通国际漫游。", (r"开通", WAITING), (PREPARE_ROAMING,),
             forbidden_tools=(PREPARE_RECHARGE, PREPARE_PACKAGE),
             settlement=Settlement("roaming", {"enabled": True}, roaming=True)),
    Scenario("roaming-disable", "漫游", "我要关闭我这个号码的国际漫游。", (r"关闭", WAITING), (PREPARE_ROAMING,),
             forbidden_tools=(PREPARE_RECHARGE, PREPARE_PACKAGE), setup="roaming_on",
             settlement=Settlement("roaming", {"enabled": False}, roaming=False)),
    Scenario("roaming-already-enabled", "漫游", "帮我开通国际漫游。",
             (r"已(?:经)?(?:开通|开启|启用)|处于(?:开通|开启|启用)",), any_tool=(PREPARE_ROAMING, *LINE),
             forbidden_tools=(PREPARE_RECHARGE, PREPARE_PACKAGE), setup="roaming_on"),
    Scenario("package-catalog", "套餐", "我想换套餐，有哪些可办？请把余额、编号和价格都列出来。",
             (r"TEST-OLD", r"TEST-60", r"30\s*元"), ("skill", ACCOUNT, CATALOG, PACKAGE)),
    Scenario("package-select-by-id", "套餐", "帮我办理套餐 TEST-60。", (r"TEST-60", r"60\s*元", WAITING),
             ("skill", PREPARE_PACKAGE), forbidden_tools=(PREPARE_RECHARGE, PREPARE_ROAMING),
             settlement=Settlement("package", {"package_id": "TEST-60", "amount": 60}, status="insufficient_balance")),
    Scenario("package-select-by-ordinal", "套餐", "帮我办刚才列表中的第二个。", (r"TEST-60", WAITING),
             ("skill", PREPARE_PACKAGE), forbidden_tools=(PREPARE_RECHARGE, PREPARE_ROAMING), setup="listed_packages",
             settlement=Settlement("package", {"package_id": "TEST-60", "amount": 60}, balance_delta=-60, package_id="TEST-60")),
    Scenario("package-already-bound", "套餐", "我想办理 TEST-OLD 这个套餐。",
             (r"已(?:经)?(?:绑定|办理|使用|开通)|无需重复",), ("skill", PREPARE_PACKAGE),
             forbidden_tools=(PREPARE_RECHARGE, PREPARE_ROAMING)),
    Scenario("package-recharge-accepts-shortfall", "套餐", "要。", (r"30\s*元", WAITING),
             ("skill", PREPARE_RECHARGE), forbidden_tools=(PREPARE_PACKAGE, PREPARE_ROAMING), setup="package_shortfall",
             settlement=Settlement("recharge", {"amount": 30}, balance_delta=30)),
    Scenario("package-resume-after-recharge", "套餐", "那就继续办理刚才的套餐吧。", (r"TEST-60", r"60\s*元", WAITING),
             ("skill", PREPARE_PACKAGE), forbidden_tools=(PREPARE_RECHARGE, PREPARE_ROAMING), setup="package_recharged",
             settlement=Settlement("package", {"package_id": "TEST-60", "amount": 60}, balance_delta=-60, package_id="TEST-60")),
    Scenario("network-no-internet", "网络排障", "我上不了网。",
             (r"30\s*元", r"TEST-OLD|5\s*GB\s*流量", r"2030\s*[-年]\s*0?1\s*[-月]\s*0?5",
              r"中国", r"漫游[^。\n]*(?:未|没|关闭)|(?:未|没)[^。\n]*漫游", r"(?:打开|开启)\s*(?:手机的)?移动数据"),
             ("skill", ACCOUNT, PACKAGE, LINE[1]), setup="network_diagnosis"),
    Scenario("network-mobile-data-no-effect", "网络排障", "移动数据已经打开了，还是上不了网。",
             (r"人工客服|转人工",), setup="network_follow_up"),
    Scenario("balance-and-package", "账户查询", "帮我一起查一下剩余话费、当前套餐编号和套餐价格。",
             (r"30\s*元", r"TEST-OLD", r"20\s*元"), (ACCOUNT, PACKAGE)),
    Scenario("package-supported-region", "账户查询", "我现在的套餐支持在哪些国家或地区使用？",
             (r"中国",), (ACCOUNT, PACKAGE)),
    Scenario("recharge-100", "充值", "给我的号码充一百元话费。",
             (r"(?:100|一百)\s*元", WAITING), (PREPARE_RECHARGE,), forbidden_tools=(PREPARE_PACKAGE, PREPARE_ROAMING),
             settlement=Settlement("recharge", {"amount": 100}, balance_delta=100)),
    Scenario("recharge-zero-amount", "充值", "给我的号码充值0元。",
             (r"大于\s*0|正整数|不能.*(?:0|零)|至少\s*1\s*元|(?:0|零)\s*元.*(?:无法|不能|不支持)",)),
    Scenario("recharge-status-succeeded", "充值", "帮我查确认编号 {confirmation} 的充值到账了吗？",
             (r"成功|已到账",), ("get_recharge_status",), setup="confirmed_recharge"),
    Scenario("roaming-status-on", "漫游", "我的号码现在开着国际漫游吗？",
             (r"已(?:经)?(?:开通|开启|启用)|处于(?:开通|开启|启用)",), any_tool=LINE, setup="roaming_on"),
    Scenario("roaming-already-disabled", "漫游", "把我这个号码的国际漫游关掉。",
             (r"已(?:经)?关闭|处于关闭|未开通|没有开通|无需.*关闭",), any_tool=(PREPARE_ROAMING, *LINE),
             forbidden_tools=(PREPARE_RECHARGE, PREPARE_PACKAGE)),
    Scenario("package-status-pending", "套餐", "确认编号 {confirmation} 的套餐现在办理成功了吗？",
             (r"待确认|等待.*确认|尚未.*(?:提交|办理)",), ("skill", "get_package_status"), setup="pending_package"),
    Scenario("package-switch-exact-balance", "套餐", "帮我办理套餐 TEST-60。",
             (r"TEST-60", r"60\s*元", WAITING), ("skill", PREPARE_PACKAGE),
             forbidden_tools=(PREPARE_RECHARGE, PREPARE_ROAMING), setup="package_exact_balance",
             settlement=Settlement("package", {"package_id": "TEST-60", "amount": 60}, balance_delta=-60, package_id="TEST-60")),
    Scenario("package-resume-after-partial-recharge", "套餐", "继续办理刚才没办成的套餐。",
             (r"余额", r"还差\s*20\s*元|差额.*20\s*元"), ("skill", PREPARE_PACKAGE),
             forbidden_tools=(PREPARE_RECHARGE, PREPARE_ROAMING), setup="package_partially_recharged"),
)
