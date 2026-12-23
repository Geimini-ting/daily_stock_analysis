# daily_stock_analysis

[打开潮汐研究室](https://geimini-ting.github.io/daily_stock_analysis/) · [分析流程](skills/cmb-fortnight/SKILL.md) · [原始盲猜](records/commitment.json) · [指标判断](records/context.json)

研究招商银行 A 股（600036.SH）双周未复权收盘方向。第 001 期以 2026-12-23 收盘为基准，2026-12-30 观察，2027-01-06 核验主预测。均为北京时间 15:00。使用的数据截至 2026-12-18，基准收盘价仍缺失。研究用途，不构成投资建议。

## 第 001 期

GPT-6.3 Astra 仅看日期和读取匿名历史指标两轮回放各答对 28/52（53.85%），恒涨为 27/52。未达到 80%。这批历史窗口已复用，不能代表未来准确率。52 期的方向、日期、筛选和导出均可在网页查看。

## 本地分析与复核

需要 Python 3.10 或更新版本，无第三方依赖。将 CSV 指向已有的招商银行未复权日线，前五列按日期、开盘、收盘、最高、最低排列。可通过 `--db` 同时读取符合格式的静止 SQLite 快照。仅有 CSV 时，最新日期可能比网页更早。

```sh
CSV=../data/600036.csv
STUDY=skills/cmb-fortnight/scripts/study.py
python3 -B "$STUDY" snapshot "$CSV" --asof 2026-12-18 --origin 2026-12-23
python3 -B "$STUDY" score "$CSV" --compact
python3 -B "$STUDY" settle "$CSV"
python3 -B -m unittest discover -s tests -v
```

脚本负责从已有文件提取特征、核对登记内容和计算结果。按[分析流程](skills/cmb-fortnight/SKILL.md)在支持指定模型的会话中进行推理。使用新一期文件保存后续判断，保留原始记录。前瞻核验缺价时保持缺失，不以相邻日期替代。

GitHub Pages 从 `main` 分支的 `docs/` 发布静态页面。可直接打开 `docs/index.html` 本地预览。网页没有实时行情接口或模型密钥，不连接内部环境。请勿将原始行情、缓存、数据库、凭据或内部路径提交到公开仓库。
