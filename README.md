# ClearSMS 中国规则包（XposedSmsCode 规则转换）

把 **XposedSmsCode** 使用的中文验证码规则集，转换成 **ClearSMS** 可直接导入的 JSON 规则；同时附带一套为中国短信生态编写的分类规则（账单、交易、取件、运营商、营销、诈骗、政务、验证码），并保留可复现的转换与校验脚本。

- 目标应用：[ClearSMS](https://github.com/itsluminous/ClearSMS)（Android 短信分类器，Apache-2.0）
- 规则来源：[XposedSmsCode](https://gitlab.com/magisk3171/XposedSmsCode) / [magisk-smscode-rules](https://gitlab.com/magisk3171/shared/magisk-smscode-rules)（GPL-3.0）
- 本仓库许可证：**GPL-3.0**（沿袭上游，见 [许可证](#许可证)）

> 本仓库不含任何真实短信内容、手机号或验证码；`examples/` 中只有上游规则集自带的公开测试样例。

## 1. 项目作用

ClearSMS 通过“发送方 + 正文正则 → 分类/抽取”的 JSON 规则决定一条短信归入 Important / Promotional / Personal / OTP，并抽取金额、取件码、验证码等字段。官方内置规则以印度、巴基斯坦、越南市场为主，中文短信（955xx 银行、10086/10010、菜鸟驿站、各类验证码）识别率很低。

本仓库解决两件事：

1. **验证码**：把 XposedSmsCode 的 6 个中文规则集（84 条源规则）机械转换为 ClearSMS 的 OTP 规则（162 条，含正反两种语序），让“验证码 / 校验码 / 动态码 / 手机交易码 / 验证密码……”都能被识别并抽取 4–8 位验证码。
2. **分类**：提供一套 88 条的中国短信分类规则（账单、扣款、锁卡、额度、取件、快递、运营商、水电、基金、保险、12306、医院、学校、招聘、电商营销、14 类诈骗话术、公益/反诈/政务），并给出“88 条分类 + 5 条模板”的开箱即用合并包。

## 2. 规则文件一览

| 文件 | 条数 | 用途 | 建议 |
|---|---|---|---|
| `rules/china-plus-smscode.json` | **93** | 88 条中国分类规则 + 5 条 XposedSmsCode 标签锚定验证码模板 | **推荐直接导入**，开箱即用 |
| `rules/china-base.json` | 88 | 纯中国短信分类规则（账单/交易/取件/运营商/营销/诈骗/政务/OTP 等） | 只想要分类、不要模板时使用 |
| `rules/smscode-converted-full.json` | 162 | XposedSmsCode 中文规则全量转换（6 条标签锚定 + 78 关键词 × 2 语序） | 验证码召回优先；可能误判含“验证码”字样的营销短信 |
| `rules/smscode-converted-recommended.json` | 5 | 仅标签锚定的低风险模板（汇丰、工行、中国移动、移动云盘、SDP 统一门户） | 最保守，几乎零误判 |

所有文件都满足 ClearSMS 导入限制：单文件 ≤ 200 条、单条正则 ≤ 512 字符。

## 3. 用法：导入 ClearSMS

1. 把要用的 JSON 传到手机（数据线、网盘、聊天工具均可）。
2. 打开 ClearSMS → **设置（Settings）→ 规则（Rules）→ 导入（Import）**，选择该 JSON。
3. 导入成功后规则数会增加（导入是**合并**语义：同 `id` 覆盖，不同 `id` 追加；不会删除已有规则）。
4. **重要**：导入本身不会给历史短信重新分类。进入 **设置 → 短信（Messages）→ 重新排序短信（Sort messages again）**，确认后等待后台任务跑完；新收到的短信会即时按新规则分类。
5. 如果规则数量没有变化，通常是文件超过 200 条、正则超过 512 字符或 JSON 结构不合法——先运行第 5 节的校验脚本。

> 建议按需只导入一个文件。`china-plus-smscode.json` 与 `china-base.json` 的规则 `id` 有重叠，重复导入会按 id 覆盖，不会翻倍。

### 规则 JSON 最小示例

```json
{
  "version": "1.0-cn",
  "rules": [
    {
      "id": "cn-otp-example",
      "name": "中文验证码（关键词在前）",
      "priority": 650,
      "match": {
        "body_must_contain": ["验证码"],
        "body_pattern": "(?:验证码|校验码)[^0-9\\n]{0,12}(\\d{4,8})"
      },
      "action": {
        "category": "otp",
        "sub_category": "otp",
        "extract": { "otp_code": "$1" },
        "notification": "otp_popup"
      }
    }
  ]
}
```

字段语义（与 ClearSMS 引擎一致）：

| 字段 | 说明 |
|---|---|
| `id` | 必填且唯一；导入后会被命名空间化为 `user:<id>` |
| `priority` | 整数，越大越先匹配；**首条命中即返回** |
| `match.sender_pattern` | 对“规范化后的发送方”做正则 `find`；5 位短号（95555）保持原样，12 位以上 `106…` 会被当作电话号码规范化，不建议锚定 |
| `match.body_pattern` | 对正文做正则 `find`，取第一个匹配 |
| `match.body_must_contain` | 全部子串都必须出现（忽略大小写） |
| `match.body_must_not_contain` | 任一子串出现则跳过该规则 |
| `action.category` | `important` / `promotional` / `personal` / `otp` / `spam` |
| `action.sub_category` | `transaction` / `bill` / `bank_alert` / `delivery` / `government` / `investment` / `offer` / `scam` / `otp` / `travel` / `appointment` / `general` 等 |
| `action.extract` | `{"字段名": "$N"}`，引用 `body_pattern` 的第 N 个捕获组 |
| `action.extract_types` | 可选：`amount` / `date` / `merchant` / `transaction_type` / `text`，用于数值、日期归一化 |
| `action.notification` | 验证码规则约定用 `"otp_popup"` |

## 4. 导出方法：重新生成这些 JSON

转换脚本把上游规则集读成内存模型，再写出 ClearSMS 文档；不需要安装 Android 或 ClearSMS。

### 前置条件

- Python 3.9+
- 一份 XposedSmsCode 检出（含 `smscode/rules` 子模块），或单独克隆 `magisk-smscode-rules`

```bash
git clone --recurse-submodules https://gitlab.com/magisk3171/XposedSmsCode.git
# 规则目录：XposedSmsCode/smscode/rules/rules/
```

### 生成

```bash
# 默认从 ../XposedSmsCode/smscode/rules/rules 读取，输出到 rules/ 与 examples/
python tools/convert_smscode_rules.py

# 显式指定上游路径与输出目录
python tools/convert_smscode_rules.py \
    --source /path/to/XposedSmsCode/smscode/rules/rules \
    --locale cn \
    --out-dir rules \
    --examples-out examples/xposed-cn-examples.jsonl \
    --base rules/china-base.json
```

输出：

| 输出 | 内容 |
|---|---|
| `rules/smscode-converted-full.json` | 162 条（每条源规则 → 1 或 2 条） |
| `rules/smscode-converted-recommended.json` | 5 条标签锚定模板 |
| `rules/china-plus-smscode.json` | 88 条分类规则 + 5 条模板 = 93 条（`--base` 不存在时跳过） |
| `examples/xposed-cn-examples.jsonl` | 上游 `examples[]` 的回归样例（`set/rule/body/expected`） |

转换规则细节、语义差异与验证数据见 [docs/CONVERSION.md](docs/CONVERSION.md)。

### 校验

```bash
# 全部 rule 文件的 schema / 正则 / 提取组检查
python tools/validate_rules.py

# 上游 86 条样例必须 100% 命中期望验证码
python tools/validate_rules.py --rules rules/smscode-converted-full.json \
    --examples examples/xposed-cn-examples.jsonl

# 可选：用一份本地短信 JSONL（address/body）看分类分布
python tools/validate_rules.py --rules rules/china-plus-smscode.json \
    --corpus /path/to/sms_dump.jsonl
```

当前结果：4 个文件 0 problem；样例 **86/86**；只用转换规则跑 143 条真实短信得到 51 条 OTP、0 条非 OTP 误命中；`china-plus` 与 88 条分类包在同一语料上 0 差异。

## 5. 数据来源

| 数据 | 来源 | 版本 |
|---|---|---|
| 中文验证码规则 | [magisk-smscode-rules](https://gitlab.com/magisk3171/shared/magisk-smscode-rules)，经 XposedSmsCode 的 `smscode/rules` 子模块引入 | 提交 `c51b8da`，索引 `generatedAt 2026-10-22`，6 个 `zh-CN` 规则集 / 84 条规则 |
| 规则语义参考 | XposedSmsCode `smscode/core` 的验证码识别实现 | 同一检出 |
| 目标格式与引擎语义 | [ClearSMS](https://github.com/itsluminous/ClearSMS) 的 `RuleEngine` / `RuleImporter` / `SenderNormalizer` | Apache-2.0 |
| 88 条分类规则 | 依据个人短信语料（143 条，2026-10-07–2026-12-03）与公开的中国短信模板编写；**语料本身未入库** | 本仓库原创，按 GPL-3.0 发布 |

上游规则集的完整清单与哈希见 [docs/UPSTREAM.md](docs/UPSTREAM.md)。

## 6. 目录结构

```
.
├── README.md
├── LICENSE                     # GPL-3.0 全文（与 XposedSmsCode 一致）
├── rules/
│   ├── china-plus-smscode.json         # 93 = 88 + 5（推荐）
│   ├── china-base.json                 # 88 分类规则
│   ├── smscode-converted-full.json     # 162
│   └── smscode-converted-recommended.json  # 5
├── examples/
│   └── xposed-cn-examples.jsonl        # 86 条上游样例（回归用）
├── tools/
│   ├── clearsms_engine.py              # ClearSMS 规则校验 + 引擎模拟
│   ├── convert_smscode_rules.py        # 上游规则 → ClearSMS JSON
│   └── validate_rules.py               # CLI 校验/回放
└── docs/
    ├── CONVERSION.md                   # 字段映射、语义差异、验证数据
    └── UPSTREAM.md                     # 上游仓库、版本、规则集清单
```

## 7. 兼容性说明

- 规则面向支持“规则导入”的 ClearSMS；`notification: "otp_popup"` 用于验证码弹窗，若版本不支持会退化为普通分类。
- 已在 Android 16 真机上实测 88 条分类规则：142 条短信 UNKNOWN 137 → 0，OTP 55、IMPORTANT 68、PROMOTIONAL 19，与应用内引擎 142/142 一致。
- 正则遵循 Java `Pattern` 语法；导入器拒绝以 `.*` / `[\s\S]*` 开头的 pattern，也不接受 `body_pattern` 之外的复杂结构。
- 验证码规则偏“召回”：含“验证码”字样的营销/提示短信可能被判为 OTP（例如“请勿泄露动态验证码”），需要更保守时改用 `smscode-converted-recommended.json` 或调低对应规则优先级。

## 8. 许可证

本仓库以 **GNU General Public License v3.0** 发布，全文见 [LICENSE](LICENSE)。选择 GPL-3.0 是为了与规则来源保持一致：

- `rules/smscode-converted-*.json` 是 XposedSmsCode / magisk-smscode-rules（GPL-3.0）规则集的衍生作品，必须按 GPL-3.0 分发，并保留来源与修改说明（见各规则 `contributed_by` 字段）。
- `rules/china-base.json`、`tools/`、文档为本仓库原创，同样按 GPL-3.0 提供。
- ClearSMS 本身是 Apache-2.0；**导入 JSON 不会改变 ClearSMS 的许可证**。但若要把本仓库的规则文件并入 Apache-2.0 项目再分发，需同时满足 GPL-3.0 的义务（提供完整对应源码、保留声明、同样以 GPL 分发该部分）。

上游版权归其各自作者所有；本项目与 XposedSmsCode、ClearSMS 官方无隶属关系。

## 9. 免责声明

规则依据公开规则集与有限样本编写，无法覆盖所有银行、运营商、平台与诈骗话术；分类结果可能出错，验证码抽取也可能命中非验证码数字。请勿将本项目用于拦截、伪造或转发他人验证码；导入前建议先在小范围短信上验证。
