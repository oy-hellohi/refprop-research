# refprop-research

让智能体调用电脑上已经安装的 NIST REFPROP 9.1，通过压力与比焓查询纯工质主体温度 Tb。计算在本地完成，Python 标准库直接调用 REFPRP64.DLL。

| 功能 | 当前状态 |
|---|---|
| Tb | 作者已在本机用 REFPROP 9.1 手工验算，已核对的算例可信。不同工质和工况仍需按研究要求复核。 |
| Re、Pr、Nu 与输运物性 | 需显式启用，尚未经过作者验算，不保证准确性，后续会发布补丁。 |
| 数据提取 | 不提供。请事先整理好工质、压力、比焓等数值。 |
| 其他版本 | 目前只支持 Windows 64 位 REFPROP 9.1。其他版本的调用方法可能不同。 |

## 给智能体安装

把仓库克隆到智能体的技能目录。以 Codex 和 PowerShell 为例，目标目录应为空。已有本地版本时请保留原目录，另行选择测试位置。

```powershell
git clone https://github.com/oy-hellohi/refprop-research.git "$HOME/.codex/skills/refprop-research"
cd "$HOME/.codex/skills/refprop-research"
$env:RPPREFIX = 'C:\Program Files (x86)\REFPROP'
python scripts/cli.py --fluid R134A --p-mpa 4.26 --h-kj-kg 310
```

请将路径替换为自己的安装目录，目录下应有 REFPRP64.DLL 和 fluids 文件夹。需要 64 位 Python 3.10 或更高版本。仓库不包含 NIST 软件、物性库或授权文件。

示例结果按两位小数显示为 **347.96 K**。智能体加载 [SKILL.md](SKILL.md) 后，可直接要求「用 $refprop-research 计算 R134a 在绝压 4.26 MPa、比焓 310 kJ/kg 下的 Tb」。其他支持读取 Markdown 的智能体也可依照该文件调用脚本。

## 试验性无量纲数

```powershell
python scripts/cli.py --fluid R134A --p-mpa 4.26 --h-kj-kg 310 --experimental --diameter-m 0.01 --mass-flux 400 --htc 1000
```

这是演示输入。质量通量用 kg/(m²·s)，HTC 用 W/(m²·K)，直径用 m。脚本用 REFPROP 的主体物性代入公式，详细输入、公式和失败处理见 [SKILL.md](SKILL.md)。仅限单相纯工质。不同参考态的比焓不能直接混用。
