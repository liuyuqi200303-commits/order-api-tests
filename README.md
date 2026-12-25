# 电商订单与库存接口自动化测试

[![Regression](https://github.com/liuyuqi200303-commits/order-api-tests/actions/workflows/tests.yml/badge.svg)](https://github.com/liuyuqi200303-commits/order-api-tests/actions/workflows/tests.yml)

用一个库存只有 5 件的模拟商店，验证从登录到退款的交易流程。87 条 Pytest 用例覆盖请求校验、订单状态、用户隔离、金额和库存。支付与退款只变更本地状态，不调用外部支付服务。

**快速演示**　运行 `python -m pytest -v -k "last_item or concurrent_retries"`。一次让两位请求者争抢最后一件商品，另一次用 5 个线程重试同一笔订单。前者只能有一次创建成功，后者应返回同一个订单 ID，最终都要读数据库验证库存。

## 运行回归

使用 Python 3.12。建议在独立的虚拟环境中运行。

```bash
python -m pip install -r requirements.txt
python -m pytest -q --clean-alluredir --junitxml=artifacts/results.xml
python export_cases.py
npx --yes allure-commandline@2.46.1 generate artifacts/allure-results --single-file -o artifacts/report --clean
```

最后一步需要 Node.js 与 Java 17。打开 `artifacts/report/index.html` 查看报告。Excel 用例表位于 `artifacts/cases.xlsx`，从本次 JUnit XML 和 [预期行为](checks.txt) 生成。日志见 `artifacts/run.log`。也可在 Actions 下载每次构建的结果包。


## 结构与数据流

```mermaid
flowchart LR
  YAML[cases.yaml] --> Tests[Pytest]
  Tests --> Client[Requests]
  Client --> API[Flask]
  API --> DB[(SQLite / MySQL)]
  Tests -->|SQL 核对库存和订单| DB
  Tests --> Reports[Allure / JUnit / Excel]
```

默认使用 SQLite。切换 MySQL 8 时，请仅使用独立测试实例，设置 QA_MYSQL_PORT、QA_MYSQL_USER、QA_MYSQL_PASSWORD。连接固定指向 127.0.0.1。账号需要创建和删除测试库的权限，每个用例只操作自己创建的随机 qa_ 库。不要连接生产库。

## 测试计划与验收

- 登录接口 POST /login 使用演示账号 alice 或 bob，密码 demo123。Authorization 保存会话凭据，请求体 token 是订单幂等键。退出后旧凭据应返回 401。
- PUT /cart 设置单商品数量，POST /checkout 结算。库存不足应保留购物车。单价 1000 分，HALF 半价，SAVE10 满两件减 1000 分。预期金额独立写在 [定价表](cases.yaml)。
- POST /orders 下单，GET /orders/1 查询，追加 /pay、/cancel 或 /refund 发送 POST。待支付可取消，已支付可全额退款，不允许重复返还库存。
- 先跑金额与状态，再跑重试和并发。以 HTTP 响应、订单行数和库存余量共同作为通过条件。

## 回归记录与面试复盘

[本地执行汇总](results.txt) · [用例和预期结果](checks.txt)

**如何确认重试没有重复扣减？** 检查并发响应中只有一次 201，其余为 200，再确认只有一条订单，库存从 5 降到 3。事务先更新互斥行来串行处理，适合演示正确性，不能据此推断生产吞吐量。

**缺陷记录**　本轮未记录已确认的交易缺陷。仍需关注结算请求复用已有订单键时的语义，当前按同一用户和键返回旧订单。此项目只模拟单商品、单进程服务，没有真实支付回调或分布式锁。
