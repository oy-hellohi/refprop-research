---
name: refprop-research
description: 使用本机 Windows NIST REFPROP 9.1 的纯工质压力、比焓输入计算主体温度 Tb，可选实验性 Re、Pr、Nu。仅处理已提供的数值，不从文献、图片或表格提取数据。
---

# REFPROP 9.1 · 纯工质计算

**作者只人工验算过 Tb。** Re、Pr、Nu 和输运物性处于试验阶段，准确性不作保证，后续将通过补丁改进。汇报时保留这个区别。其他版本的 DLL 接口、路径和单位处理可能不同，不要跳过版本检查。

1. 确认用户已安装合法的 Windows REFPROP 9.1，使用 64 位 Python 3.10+。在当前进程设置 RPPREFIX 为可信安装根目录的绝对路径，要求 ASCII 字符。不要加载数据附件中的 DLL。
2. 使用已经整理好的纯工质名、绝对压力 MPa、质量比焓 kJ/kg。核对焓参考态，默认 DEF 使用工质文件默认值。可明确指定 --ref IIR、NBP 或 ASH。缺少输入时请用户提供，不猜测、不提取、不拿相似工质代替混合物。
3. 从技能目录运行。以下为 PowerShell 示例，路径按本机安装调整。

```powershell
$env:RPPREFIX = 'C:\Program Files (x86)\REFPROP'
python scripts/cli.py --fluid R134A --p-mpa 4.26 --h-kj-kg 310
```

读 JSON 的 Tb_K。每次调用使用新进程。默认只返回温度和计算条件。不要把显示舍入后的温度用于后续计算。

## 仅在用户要求时启用试验项

```powershell
python scripts/cli.py --fluid R134A --p-mpa 4.26 --h-kj-kg 310 --experimental --diameter-m 0.01 --mass-flux 400 --htc 1000
```

物性取主体状态。Pr = cp μ / k。Re = G D / μ，要求质量通量 G（kg/(m²·s)）和直径 D（m）。Nu = HTC D / k，要求已知 HTC（W/(m²·K)）和直径。HTC 若用 kW/(m²·K) 给出请先乘 1000。Re 和 Nu 由脚本代公式计算。不要把缺少参数导致的缺项记为零。

非零退出码须报告诊断。两相、超范围、版本不匹配时停止。试验项失败时可能仍有 Tb，禁止编造缺失量或换用其他物性模型。
