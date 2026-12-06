# 转换说明：XposedSmsCode 规则 → ClearSMS 规则

## 1. 两边模型有什么不同

**XposedSmsCode（`smscode-rules` schema）** 一条规则描述“关键词 + 验证码正则”：

```json
{
  "id": "verification-code-after-label",
  "company": "汇丰银行中国",
  "codeKeyword": "验证码",
  "codeRegex": "(?<=验证码[:：])\\d{4,8}",
  "priority": 60,
  "rejectedSuffixes": ["mb", "gb", "元", "日"],
  "examples": [{"body": "……验证码：1234……", "expectedCode": "1234"}]
}
```

运行时会先找关键词、再扫正则，要求候选码与关键词的距离不超过 30 个字符，排除“带单位后缀”的候选（金额、流量、日期），并在多个候选中按“就近 → 6 位优先”挑选。

**ClearSMS** 一条规则只有**一个** `body_pattern` 正则（`find()` 取第一个匹配），用 `$1` 取出验证码；`body_must_contain` / `body_must_not_contain` 是附加的包含/排除子串，`sender_pattern` 过滤发送方。

## 2. 字段映射

| XposedSmsCode | ClearSMS | 说明 |
|---|---|---|
| `codeKeyword` | `match.body_must_contain[0]` + 正则中的字面量 | 同时作为硬条件和“关键词距离”锚点 |
| `codeRegex` | `match.body_pattern`（包一层捕获组） | 只保留最右侧的代码 token，避免改动前后瞻/后顾 |
| `rejectedSuffixes` | 正则末尾的 `(?!...)` 断言 | 默认集合：`mb/gb/kb/tb/pb/byte/bytes/元/角/分/块/年/月/日/号/时/点/點/秒` |
| `senderRegex` | `match.sender_pattern` | 上游较少使用；有则原样保留 |
| `priority` | 重新编号到 700–539 | 上游优先级只在套装内可比，这里保持“标签锚定在前、通用关键词在后” |
| `company` / `name` | 规则 `name` 前缀 `[SmsCode]` | 仅可读性 |
| `packageNameHint` | 丢弃 | ClearSMS 无包名维度 |
| `examples[].expectedCode` | `examples/xposed-cn-examples.jsonl` | 用于回归，不进入规则文件 |

## 3. 一条源规则如何变成两条

通用关键词规则（如“验证码”）只锚定“关键词在验证码之前”，会漏掉“123456 是您的验证码”这类语序。转换器因此同时生成：

- **after**：`关键词 + 非字母数字间隔{0,30} + (代码)`，例如
  `(?i)验证码[^0-9A-Za-z\n]{0,30}?(\d{4,8})(?!(?:[0-9A-Za-z]|(?:…单位…)))`
- **before**：`(代码) + 非数字间隔{0,30} + 关键词`，id 追加 `-rev`

标签锚定的规则（源正则自带 `(?<=…)` 或带 `company`）只保留一条，直接给代码 token 加捕获组：

```
(?<=验证码[:：])(\d{4,8})(?!(?:[0-9A-Za-z]|(?:bytes|…|秒)))
```

## 4. 已知语义差异（转换无法 100% 等价）

1. **候选选择**：XposedSmsCode 取“离关键词最近”的候选，6 位优先；ClearSMS 正则取第一个匹配。间隔窗口收紧到 30 字符、并用两条方向变体近似，绝大多数短信等价，但一条短信里出现多个候选码时结果可能不同。
2. **动态启发式**：上游还会跳过 URL、金额、日期等上下文；ClearSMS 只能靠正则断言近似，无法表达“整条短信级别”的判定。
3. **包名/应用提示**：`packageNameHint` 没有对应字段，已丢弃。
4. **规则优先级**：上游按套装维护；ClearSMS 是全局单一优先级，这里用 700–539 连续编号保证确定性，不保留上游原值。
5. **集合上限**：ClearSMS 单文件最多 200 条、单 pattern 最多 512 字符。162 条与 93 条均在限制内；如自行裁剪无限制，合并多个文件时注意不要超过 200。

## 5. 验证方法与结果

| 检查 | 结果 |
|---|---|
| Schema / id 唯一 / 类别词表 / 正则编译 | 0 problem（4 个文件） |
| 上游 `examples` 回放（86 条样例，期望验证码） | **86/86** 命中 |
| 只用转换规则跑 143 条真实短信 | 51 条 OTP，**0 条**非 OTP 误命中 |
| 转换规则 + 88 条分类规则合并后跑同一语料 | 仅 2 条变化：95566 Apple Pay 开卡成功短信含“请勿泄露…动态验证码…”字样，被判 OTP（上游关键词启发式的同款行为） |
| `recommended` + 88 条分类规则 | **0** 变化 |
| 真机（ClearSMS，142 条短信导入 88 条分类规则） | UNKNOWN 137 → 0；OTP 55、IMPORTANT 68、PROMOTIONAL 19；与应用内引擎 142/142 一致 |

复现：

```bash
python tools/convert_smscode_rules.py --source ../XposedSmsCode/smscode/rules/rules
python tools/validate_rules.py
python tools/validate_rules.py --rules rules/smscode-converted-full.json \
    --examples examples/xposed-cn-examples.jsonl
```

`created_at` 固定为 `2026-12-04`，因此同一上游版本重复转换得到的 JSON 字节一致（便于 diff）。
