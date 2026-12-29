# 12306 铁路购票实训项目

基于 Vue 3、FastAPI 和 MySQL 的铁路购票演示。登录后可以查票、确认订单、在铁路地图上查看乘车区间和计划到达时间，并更新个人显示名称。近期演示班次来自公开时刻表快照，票价和库存按实训规则生成。

## 项目文档

- [快速启动](快速启动.md) 包含日常启动顺序、演示账号及常见报错处理。
- [需求分析文档](docs/需求分析文档.md) 描述业务范围、功能需求和验收条件。
- [总体设计文档](docs/总体设计文档.md) 描述分层架构、模块职责、数据流和扩展方案。
- [详细设计文档](docs/详细设计文档.md) 说明接口、路由、数据库约束和关键算法。

## 本地运行

需要 Node.js 22.18+ 或 24.12+、Python 3.11+、MySQL 8.0。从工作区根目录执行以下命令。

1. 以 MySQL 管理员身份分别创建 `railway_12306_dev`、`railway_12306_test` 两个 `utf8mb4` 数据库，以及只对各自数据库有权限的 `railway_app`、`railway_test` 账号。将 `backend/.env.example` 复制为 `backend/.env`，填写开发库的主机、端口和凭据。密码含有 `@`、`:` 等字符时，对密码做 URL 编码。Database Client JDBC 选择 MySQL 驱动，填写相同的主机、端口、数据库和账号即可查看数据。
2. 安装后端依赖、迁移表结构，并在首次配置的空开发库导入时刻快照。对已有开发库重复执行 `replace-compass` 会清除全部业务数据，包括订单、乘客和用户资料。日常扩展可查询日期请用 `seed-demo`。

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
   cd backend
   ..\.venv\Scripts\python.exe -m alembic upgrade head
   ..\.venv\Scripts\python.exe -X utf8 -m app.data fetch-compass
   ..\.venv\Scripts\python.exe -X utf8 -m app.data replace-compass --database railway_12306_dev
   ..\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8010
   ```
3. 在另一个终端打开 `frontend/`，执行 `npm ci` 和 `npm run dev`，访问 `http://localhost:5173/`。Vite 将 `/api` 代理到 `http://127.0.0.1:8010`，后端接口文档位于 `http://127.0.0.1:8010/docs`。生产构建使用 `npm run build`，部署时由同域反向代理将 `/api` 转发给 FastAPI，并让前端页面路径回退到 `index.html`。HTTPS 部署设置 `SESSION_COOKIE_SECURE=true`，将实际站点加入 `TRUSTED_ORIGINS`。
4. 点击登录页的“填入演示账号”，或使用 `rail_demo` / `RailDemo2026!`。在查票页点击“试查 北京西 → 长沙南”，可用 `G1` 验证经停。预订后点击“填入虚构乘客”并确认订单。在“铁路地图”的侧栏选择订单，或从订单详情点击“在地图上查看”。跨周演示时重新执行 `seed-demo`，已有班次的余票和订单会保留。

前端骨架由 `npm create vue@latest frontend -- --router --pinia --bare` 生成。`frontend/src/views` 放页面，`frontend/src/stores` 管理会话，`backend/app` 按登录、时刻查询、下单、规则和导入拆分。数据库迁移位于 `backend/migrations`。

当前工作区已使用独立的本地 MySQL 实例完成初始化，端口为 `33306`，`backend/.env` 已配置。现有的 `3306` 实例保持原配置。以下命令可从根目录重启工作区实例。

```powershell
$dataDir = (Resolve-Path '.runtime/mysql').Path
mysqld --no-defaults "--datadir=$dataDir" --bind-address=127.0.0.1 --port=33306 --mysqlx=OFF --log-error=railway.err
```

## 数据与业务规则

- 当前时刻源是车次罗盘发布的 2026-12-29 快照，固定提交为 `5a4e0c5420770f0ec3e88d044e30c3bcc00d0bf5`。列车时刻来自中国铁路 12306 公开发布的时刻表，仅作出行参考，与 12306 无关联。导入包含 3,321 个车站、14,131 条时刻模板和 126,940 条经停记录。快照和坐标文件的 SHA-256 由导入器检查，下载结果与导入报告位于本地 `backend/data/`。[车次罗盘快照](https://github.com/et4f/train-compass/tree/5a4e0c5420770f0ec3e88d044e30c3bcc00d0bf5/data) · [快照许可](backend/data/train-compass-LICENSE.txt)
- 该快照于北京时间 2026-12-29 13:01 生成，时刻表自 2026-12-28 起生效，上游标注的主窗口为 **2026-12-29 至 2027-01-04**。逐日开行标记的日期轴为 **2026-12-29 至 2027-01-19**，实际采样日为 2026-12-29、12-30 和 2027-01-01、01-05、01-12、01-19。上游将开行日期标为低可信度，演示班次仅供实训。
- 本地首次生成的演示窗口为 **2026-12-29 至 2027-01-04**。`seed-demo` 从 G、D、C 车次模板生成模拟库存，默认以执行当天为首日生成七天，并补生成首日前一天的始发班次，以覆盖跨日后从中途站上车的行程。有逐日开行标记时使用该标记，其余日期按快照的星期字段推演。查询按上车日匹配，窗口末日始发的跨日班次可能在次日仍可查询。票价和库存为本地模拟数据。原 Parse12306 工作簿仍可用旧版 `fetch`、`import` 命令单独导入。[Parse12306](https://github.com/metromancn/Parse12306/tree/6fc9f94512b80238bb862b6825e15470bf83e40b)
- 铁路地图参照 rail-map-cn 的纸本图册布局，通过 MapLibre 展示 432 条实际线路和 3,300 座客运车站。按最高运营速度着色，可搜索线路和站名、筛选速度、点击查看档案，并切换行政标注。图层和字体随前端部署，底图使用 Natural Earth，订单区间以红色虚线按经停顺序叠加。[rail-map-cn](https://github.com/saikewei/rail-map-cn/tree/f3b601415aeea04b8e62aa673359bdef3501714c) · [数据来源与许可](frontend/public/rail-atlas/SOURCES.txt)
- 城市目录来自车次罗盘快照，共 450 个铁路城市，按拼音首字母连续滚动。输入中文、拼音、首字母或电报码可联想。选择城市会搜索市内各车站，也可以单独指定车站。
- 乘车日期按中国标准时间和上车站出发日期匹配。今天及以后的车票可预订，早于今天的班次仍可查询，已确认订单可继续查看。结果按出发时间或总历时排序。例如 `23:50` 到次日 `00:20` 的历时为 30 分钟。沿途面板区分计划和预计到达，历史演示班次的预计到达为空。
- 区间余票为所经区段的最小可售量，区间单价为区段演示票价之和。新订单按票种逐人计价，演示保险按占座旅客每人 300 分。草稿有效期 15 分钟，确认时只扣占座乘客的库存。
- 本项目模拟全价票、学生优惠票、持证优待票、儿童优惠票和免票儿童申报。学生票按模拟全价的 75%，持证优待票和儿童优惠票按 50%。学生资格需满足每学年四次单程、规定区间和资质核验。持证优待票适用于残疾军人、伤残人民警察和国家综合性消防救援队伍残疾人员等规定证件持有人。新订单不再按金额满减。旧订单仍按历史实付金额展示。[12306 旅客运输规程](https://kyfw.12306.cn/otn/gonggao/saleTicketMeans.html) · [国铁集团优惠措施报道](https://www.cqn.com.cn/zgzlb/content/2025-09/11/content_9123093.htm)
- 儿童年龄按乘车日计算。每名持票成年人可提前申报一名未满 6 周岁且不单独占座的儿童。超过免票名额或单独占座的未满 6 周岁儿童，以及年满 6 周岁未满 14 周岁的儿童，须购买儿童优惠票。学生和持证资格由用户在实训中声明，系统未接入实名核验、跨订单优惠次数或实际公布票价。
- 页面设计以课程项目库中的查询结果页和订单填写页为依据。知乎文章与 CSDN 专栏的浏览器访问返回 HTTP 403，专栏正文和内文尚未核验。[课程项目库](resource/前端开发方向课程项目库.docx) · [实训课件](resource/前端项目开发实训指导课件.md) · [Vue 3 实训要求](<resource/前端项目实训要求（Vue%203%20纯前端项目）.md>) · [知乎文章](https://zhuanlan.zhihu.com/p/1896984460299326817) · [CSDN 专栏](https://blog.csdn.net/weixin_46068120/category_11625024.html)

## 类图

```mermaid
classDiagram
    class User {
        +int id
        +string username
        +string password_hash
    }
    class LoginSession {
        +string token_digest
        +datetime expires_at
    }
    class Station {
        +string code
        +string name
        +string pinyin
        +float latitude
        +float longitude
    }
    class Schedule {
        +string code
        +string internal_number
        +string service_days
    }
    class ScheduleStop {
        +int seq
        +int arrival_minute
        +int departure_minute
    }
    class Run {
        +int id
        +date service_date
    }
    class RunStop {
        +int seq
        +datetime arrival_at
        +datetime departure_at
        +datetime estimated_arrival_at
    }
    class Inventory {
        +string seat_class
        +int segment_seq
        +int remaining
        +int fare_fen
    }
    class Draft {
        +string id
        +int from_seq
        +int to_seq
        +datetime expires_at
    }
    class Order {
        +string id
        +int ticket_fen
        +int insurance_fen
        +int discount_fen
        +int total_fen
    }
    class OrderPassenger {
        +string name
        +string demo_id_tail
    }
    User "1" -- "0..*" LoginSession : 登录会话
    User "1" -- "0..*" Draft : 创建
    Station "1" -- "0..*" ScheduleStop : 模板经停
    Station "1" -- "0..*" RunStop : 班次经停
    Schedule "1" *-- "2..*" ScheduleStop : 站序
    Schedule "1" -- "0..*" Run : 实例化
    Run "1" *-- "2..*" RunStop : 到发日期
    Run "1" *-- "1..*" Inventory : 相邻区段
    Run "1" -- "0..*" Draft : 乘车班次
    RunStop "1" -- "0..*" Draft : 出发站
    RunStop "1" -- "0..*" Draft : 到达站
    Draft "1" -- "0..1" Order : 确认
    Order "1" *-- "1..5" OrderPassenger : 乘客
```

## 用例图

用 Mermaid 流程图绘制参与者、系统边界及 UML 的 `include` 和 `extend` 关系。

```mermaid
flowchart LR
    Rider[购票用户]
    subgraph System[12306 铁路购票实训]
        Login([登录])
        Search([查询车票])
        Suggest([联想车站])
        Filter([筛选与排序])
        Stops([查看沿途经停])
        Reserve([创建订单草稿])
        Submit([确认模拟订单])
        Passenger([校验乘客])
        Stock([校验并扣减余票])
        Price([计算订单金额])
        Insurance([添加保险])
        TicketType([按票种计算票价])
    end
    Rider --- Login
    Rider --- Search
    Rider --- Reserve
    Rider --- Submit
    Suggest -. "«extend»" .-> Search
    Filter -. "«extend»" .-> Search
    Stops -. "«extend»" .-> Search
    Submit -. "«include»" .-> Passenger
    Submit -. "«include»" .-> Stock
    Submit -. "«include»" .-> Price
    Insurance -. "«extend»" .-> Price
    Price -. "«include»" .-> TicketType
```

## 顺序图

```mermaid
sequenceDiagram
    actor Rider as 购票用户
    participant Vue as Vue / Pinia
    participant API as FastAPI
    participant DB as MySQL / InnoDB
    Rider->>Vue: 打开首页或受保护链接
    Vue->>API: GET /auth/me
    alt 会话缺失或失效
        API-->>Vue: 401
        Vue-->>Rider: 显示登录页
        Rider->>Vue: 输入实训账号
        Vue->>API: POST /auth/login
        API->>DB: 验证账号并保存会话
        API-->>Vue: 设置 HttpOnly Cookie
    end
    Rider->>Vue: 输入站名并查询
    Vue->>API: GET /stations, GET /trains
    API->>DB: 查班次、区段余票和价格
    DB-->>API: 返回匹配结果
    API-->>Vue: 班次、历时及席别
    opt 查看沿途经停
        Vue->>API: GET /runs/{runId}/stops
        API->>DB: 读取经停及到发时刻
        API-->>Vue: 返回经停列表
    end
    Rider->>Vue: 选择车次与席别
    Vue->>API: POST /booking-drafts
    API->>DB: 写入草稿及截止时间
    API-->>Vue: 草稿 ID
    Rider->>Vue: 填写乘客并提交
    Vue->>API: POST /booking-drafts/{id}/submit
    API->>DB: 锁定草稿，查找已有订单
    alt 重复提交
        API-->>Vue: 返回已有订单
    else 草稿过期
        API-->>Vue: 410，请重新预订
    else 可处理的草稿
        API->>DB: 按区段站序加锁并核对余票
        alt 余票不足
            API->>DB: 回滚事务
            API-->>Vue: 409，余票不足
        else 余票充足
            API->>API: 以整数分重新计价
            API->>DB: 扣库存并写入订单，提交事务
            API-->>Vue: 返回订单确认
        end
    end
```

## 并发与后续扩展

- FastAPI 通过异步连接池访问 MySQL。`DB_POOL_SIZE` 和 `DB_MAX_OVERFLOW` 分别控制每个 worker 的固定连接和临时连接，部署时应按 worker 数计算总连接预算。会话和订单在 MySQL，支持用 `uvicorn app.main:app --workers 2 --port 8010` 启动多个 worker。
- 查询使用车站与出发时间的联合索引，并分页聚合区段库存。提交按固定顺序锁定草稿和区段库存，同一事务写订单并扣库存。唯一草稿订单约束保证网络重试复用原订单。超时返回 `410`，余票不足返回 `409`，数据库连接耗尽或暂时不可用返回 `503`。
- 铁路中转推荐可在独立查询服务里读取班次与车站数据，接收起终点、乘车日期、时间与价格权重，返回按权重排序的分段行程和换乘时间。线路可视化使用车站经纬度和经停顺序，统计可视化通过聚合接口取数。沿途 ETA 可由后续数据源写入班次经停记录的 `estimated_arrival_at`，保留计划时刻供对照。

## 验收

- 从受保护的查询地址进入，核对登录后回跳、刷新恢复会话和 URL 查询。使用 `G1` 核对北京西、武汉和长沙南的经停。确认订单后打开铁路地图，核对高亮只覆盖购票区间，选择经停站后地图定位该站。预订后刷新可验证倒计时，提交后刷新可重读原订单。
- 在迁移后的 `_test` 库运行并发集成测试。测试使用 30 份独立草稿争抢同班次、同席别、两个相邻区段的 5 张余票，断言 5 单成功、25 单返回 `409`、两区段库存均为零。测试还覆盖草稿超时、后一区段库存不足、并发重试只生成一张订单，以及 `23:50 → 00:20` 的跨日查票。它输出吞吐量和 P95 延迟，测量范围是本机 ASGI 和真实 MySQL。
- Windows、Python 3.13、MySQL 8.0.44 环境的一次测试结果为 5 单成功、25 单余票不足、约 322 请求/秒、P95 85.2 毫秒。吞吐量包含返回余票不足的请求。

  ```powershell
  cd backend
  $env:TEST_DATABASE_URL = 'mysql+aiomysql://railway_test:<密码>@127.0.0.1:3306/railway_12306_test?charset=utf8mb4'
  $env:DATABASE_URL = $env:TEST_DATABASE_URL
  ..\.venv\Scripts\python.exe -m alembic upgrade head
  ..\.venv\Scripts\python.exe -X utf8 -m pytest -q -s
  Remove-Item Env:DATABASE_URL, Env:TEST_DATABASE_URL
  ```
