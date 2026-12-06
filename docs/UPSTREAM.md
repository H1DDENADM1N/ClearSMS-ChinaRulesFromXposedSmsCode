# 上游数据来源与版本

本仓库的 `smscode-converted-*.json` 由 **XposedSmsCode** 使用的中文验证码规则集转换而来，不是手工抄写。

## 来源仓库

| 项目 | 地址 | 用途 | 许可证 |
|---|---|---|---|
| XposedSmsCode（magisk3171 fork） | https://gitlab.com/magisk3171/XposedSmsCode | 提供规则消费方与语义参考（`smscode/core` 中的 `SmsCodeUtils`） | GPL-3.0 |
| magisk-smscode-rules | https://gitlab.com/magisk3171/shared/magisk-smscode-rules | 规则集本体（`rules/`、`schemas/`、`_meta/rules-index.json`） | GPL-3.0 |
| ClearSMS | https://github.com/itsluminous/ClearSMS | 目标规则格式与引擎语义（`RuleEngine`、`RuleImporter`、`SenderNormalizer`） | Apache-2.0 |

## 抓取时的版本

- `smscode/rules` 子模块提交：`c51b8da9588f31b1eb88dd3f5a6172f729b3c8b0`（`release/2026-10-31-1-gc51b8da`）
- 规则索引 `_meta/rules-index.json`：`generatedAt = 2026-10-22T02:53:54+00:00`，`sourceRepo = magisk3171/smscode-rules`
- 上游全部规则集：12 个文件 / 126 条规则；其中 `locale=zh-CN` 的规则集 6 个 / 84 条规则

## 参与转换的中文规则集

| 规则集 id | 名称 | 文件（相对 `rules/`） | 规则数 | 转换后形态 |
|---|---|---|---|---|
| `cn.bank.hsbc-china` | 汇丰银行中国 | `cn/bank/cn.bank.hsbc-china.json` | 1 | 标签锚定，1 条 |
| `cn.bank.icbc` | 中国工商银行 | `cn/bank/cn.bank.icbc.json` | 1 | 标签锚定，1 条 |
| `cn.carrier.china-mobile` | 中国移动 | `cn/carrier/cn.carrier.china-mobile.json` | 1 | 标签锚定，1 条 |
| `cn.carrier.china-mobile-cloud-drive` | 中国移动云盘 | `cn/carrier/cn.carrier.china-mobile-cloud-drive.json` | 2 | 标签锚定，2 条 |
| `cn.portal.unified-login` | 统一门户登录（SDP） | `cn/portal/cn.portal.unified-login.json` | 1 | 标签锚定，1 条 |
| `cn.general.default` | 中文通用验证码关键词 | `cn/general/cn.general.default.json` | 78 | 78 个关键词 × 2 个方向 = 156 条 |

合计 84 条源规则 → `smscode-converted-full.json` 162 条（6 + 156），`smscode-converted-recommended.json` 5 条（仅标签锚定模板）。

## 重新获取上游

```bash
git clone --recurse-submodules https://gitlab.com/magisk3171/XposedSmsCode.git
# 规则位于 XposedSmsCode/smscode/rules/rules/
```

或只取规则仓库：

```bash
git clone https://gitlab.com/magisk3171/shared/magisk-smscode-rules.git
```

上游更新后重新运行 `tools/convert_smscode_rules.py` 即可刷新本仓库的规则文件；`examples/xposed-cn-examples.jsonl` 也会随上游 `examples[]` 一起重新生成。
