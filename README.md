# 12306 铁路购票实训项目

基于 Vue 3、FastAPI 和 MySQL 的铁路购票实训。项目使用公开时刻表快照生成演示班次，票价、余票和订单均用于模拟，与中国铁路 12306 无关联。

## 主要功能

| 功能 | 当前实现 |
| --- | --- |
| 注册与登录 | 首页可切换注册或登录。注册时填写 18 位身份证号、显示名称和至少 8 个字符的密码。身份证号在 MySQL 中唯一，密码保存为哈希。个人信息页仅显示脱敏号码。 |
| 直达查票 | 支持铁路城市和具体车站，按中文、拼音、首字母或电报码联想。可筛选车次类型、席别和余票，按出发时间或总历时排序，分页查看并打开经停时刻。查询条件保存在 URL 中。 |
| 快捷日期与最近查询 | 选择今天、明天或后天后可提交查询。主动提交并成功的查询会按账号在当前浏览器保存最近五条去重路线。点击路线用当天日期重查，沿用表单的筛选条件，历史记录可清空。 |
| 订单与支付 | 选席别后创建 15 分钟有效的草稿。填写乘客后可直接模拟支付，或点「稍后支付」将订单存入「等待支付」。已支付订单出现在「我的订单」。个人信息页可修改显示名称。 |
| 铁路地图 | 通过 MapLibre 浏览铁路线路和车站，按运营速度筛选、切换行政标注、查看档案。可从订单详情打开地图，查看乘车区间和沿途计划时刻。 |
| 页面背景与 404 | 登录和注册页使用约 1 MB 的静音循环 MP4，可关闭并切换至静态图片。铁路地图使用交互底图，其余页面使用 `preview.jpg`。未匹配的地址显示 404，并按会话状态提供返回车票查询或登录的入口。 |
| 外观与动效 | 页头的「整体外观」切换深浅色，地图也同步换色。「去除页面切换图片」将两张火车图轮换的转场改为绿色渐变遮罩和正文淡入淡出。两项设置保存在当前浏览器。首次进入登录页和查询结果入场均遵循系统的减少动态效果设置。 |

## 项目文档

- [快速启动](快速启动.md) 包含日常启动顺序、演示账号及常见报错处理。
- [需求分析文档](docs/需求分析文档.md) 描述业务范围、功能需求和验收条件。
- [总体设计文档](docs/总体设计文档.md) 描述分层架构、模块职责、数据流和扩展方案。
- [详细设计文档](docs/详细设计文档.md) 说明接口、路由、数据库约束和关键算法。

## 答辩交付

提交总包内含代码 ZIP、实训报告、答辩 PPT 和 MP4 演示视频。演示录制了注册、登录、查询、查看经停、下单和地图回看，并以中文字幕和普通话男声讲解三层架构。PPT 每页备注含讲稿，末页「打开本地演示视频」链接到同目录 MP4。解压总包后保留 PPT 和 MP4 的相对位置即可打开播放。

## 本地运行

需要 Node.js `^22.18.0` 或 `>=24.12.0`、Python 3.11+、MySQL 8.0。首次下载时刻快照需要可从命令行调用的 `curl`。以下示例使用 Windows PowerShell。

1. 启动 MySQL，创建 `utf8mb4` 开发库 `railway_12306_dev` 和仅有该库权限的 `railway_app` 账号。首次配置时将 `backend/.env.example` 复制为 `backend/.env`，按实际环境填写连接地址与凭据。密码含有 `@`、`:` 等字符时，对密码做 URL 编码。示例配置使用 `3306`，本工作区的独立 MySQL 使用 `33306`。[工作区启动方式](快速启动.md#1-启动数据库)
2. 从项目根目录安装后端依赖并迁移数据库。首次初始化空开发库时运行下面的 `fetch-compass` 和 `replace-compass`。对已有数据库执行 `replace-compass` 会清除用户、会话、草稿和订单等业务数据。日常补充班次请使用 `seed-demo`。

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
   cd backend
   ..\.venv\Scripts\python.exe -m alembic upgrade head
   ..\.venv\Scripts\python.exe -X utf8 -m app.data fetch-compass
   ..\.venv\Scripts\python.exe -X utf8 -m app.data replace-compass --database railway_12306_dev
   ```
3. 在 `backend/` 启动后端。在另一个终端从项目根目录安装并启动前端。

   ```powershell
   ..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8010
   ```

   ```powershell
   npm --prefix frontend ci
   npm --prefix frontend run dev
   ```

   在浏览器打开 Vite 终端显示的地址，默认是 [http://localhost:5173/](http://localhost:5173/)。Vite 将 `/api` 代理到 `http://127.0.0.1:8010`，如需修改可在 `frontend/.env` 设置 `API_PROXY_TARGET`。端口或主机名变化时，将浏览器实际访问的来源加入 `backend/.env` 的 `TRUSTED_ORIGINS` 并重启后端。[接口文档](http://127.0.0.1:8010/docs) · [健康检查](http://127.0.0.1:8010/api/v1/health)
4. 点击「填入演示账号」，或使用演示身份证号 `000000200001010013` 和密码 `RailDemo2026!`。如需体验注册，可用虚构号码 `000000200001010021`，注册成功后用新密码登录。登录和注册共用动态背景，点击「取消动态背景」可改用静态图，选择会保存在浏览器中。开启系统的减少动态效果设置时使用静态图。
5. 在查票页点击「试查 北京西 → 长沙南」，预订后可点击「填入虚构乘客」并确认模拟订单。订单详情的「在地图上查看」可打开对应行程。

从旧版升级时，在 `backend/` 执行 `..\.venv\Scripts\python.exe -m alembic upgrade head` 后启动后端。迁移会为原演示账号绑定上述虚构身份证号，保留已存在的用户资料和订单。其他旧账号需由维护者核实身份并补录唯一身份证号后才可重新登录。

跨周演示时，可在 `backend/` 执行以下命令，已有班次的余票和订单会保留。可用 `--start YYYY-MM-DD` 和 `--days` 指定首日与天数，天数范围为 1 至 14。

```powershell
..\.venv\Scripts\python.exe -X utf8 -m app.data seed-demo
```

从项目根目录运行 `npm --prefix frontend run build`，产物位于 `frontend/dist/`。部署时用同域反向代理将 `/api` 转发给 FastAPI，并让前端页面路径回退到 `index.html`。HTTPS 部署设置 `SESSION_COOKIE_SECURE=true` 并配置实际站点来源。

## 代码结构

| 路径 | 职责 |
| --- | --- |
| `frontend/src/App.vue`、`frontend/src/router/`、`frontend/src/stores/auth.js` | 应用外壳、外观与转场偏好、路由守卫和会话恢复。前端使用 Vue Router、Pinia 和 Element Plus。 |
| `frontend/src/views/`、`frontend/src/components/` | 查询、购票、订单、地图和个人信息页面，以及车站联想、行程时刻、地图绘制等组件。 |
| `frontend/src/train-search.js`、`frontend/src/composables/useRecentRoutes.js` | 查票 URL 与接口参数转换、最近路线去重和本地存储。 |
| `frontend/public/rail-atlas/`、`scripts/prepare_rail_atlas.py` | 地图图层、车站索引、字体资源及图册准备脚本。 |
| `backend/app/` | FastAPI 路由、会话、班次查询、订单、计价和时刻数据导入。接口路径以 `/api/v1` 为前缀。 |
| `backend/migrations/`、`backend/tests/` | Alembic 建表与升级脚本、MySQL 集成测试。 |

## 数据与业务规则

- 当前时刻源是车次罗盘发布的 2026-12-29 快照，固定提交为 `5a4e0c5420770f0ec3e88d044e30c3bcc00d0bf5`。列车时刻来自中国铁路 12306 公开发布的时刻表，仅作出行参考，与 12306 无关联。导入包含 3,321 个车站、14,131 条时刻模板和 126,940 条经停记录。快照和坐标文件的 SHA-256 由导入器检查，下载结果与导入报告位于本地 `backend/data/`。[车次罗盘快照](https://github.com/et4f/train-compass/tree/5a4e0c5420770f0ec3e88d044e30c3bcc00d0bf5/data) · [快照许可](backend/data/train-compass-LICENSE.txt)
- 该快照于北京时间 2026-12-29 13:01 生成，时刻表自 2026-12-28 起生效，上游标注的主窗口为 **2026-12-29 至 2027-01-04**。逐日开行标记的日期轴为 **2026-12-29 至 2027-01-19**，实际采样日为 2026-12-29、12-30 和 2027-01-01、01-05、01-12、01-19。上游将开行日期标为低可信度，演示班次仅供实训。
- 本地首次生成的演示窗口为 **2026-12-29 至 2027-01-04**。`seed-demo` 从 G、D、C 车次模板生成模拟库存，默认以执行当天为首日生成七天，并补生成首日前一天的始发班次，以覆盖跨日后从中途站上车的行程。有逐日开行标记时使用该标记，其余日期按快照的星期字段推演。查询按上车日匹配，窗口末日始发的跨日班次可能在次日仍可查询。票价和库存为本地模拟数据。原 Parse12306 工作簿仍可用旧版 `fetch`、`import` 命令单独导入。[Parse12306](https://github.com/metromancn/Parse12306/tree/6fc9f94512b80238bb862b6825e15470bf83e40b)
- 铁路地图参照 rail-map-cn 的纸本图册布局，通过 MapLibre 展示 432 条实际线路和 3,300 座客运车站。按最高运营速度着色，可搜索线路和站名、筛选速度、点击查看档案，并切换行政标注。图层和字体随前端部署，底图使用 Natural Earth，订单区间以红色虚线按经停顺序叠加。[rail-map-cn](https://github.com/saikewei/rail-map-cn/tree/f3b601415aeea04b8e62aa673359bdef3501714c) · [数据来源与许可](frontend/public/rail-atlas/SOURCES.txt)
- 城市目录来自车次罗盘快照，共 450 个铁路城市，按拼音首字母连续滚动。输入中文、拼音、首字母或电报码可联想。选择城市会搜索市内各车站，也可以单独指定车站。
- 乘车日期按中国标准时间和所选上车站的出发日期匹配。今天及以后的车票可预订，早于今天的班次仍可查询，已确认订单可继续查看。未确认的草稿跨过上车日午夜后无法提交。凌晨从中途站上车的班次按次日查票，例如 `23:50` 到次日 `00:20` 的历时为 30 分钟。沿途面板区分计划和预计到达，历史演示班次的预计到达为空。
- 区间余票取所经区段库存的最小值，票价为区段演示票价之和。按票种逐人计价，演示保险按占座旅客每人 300 分。待支付订单保留提交时的金额，支付时才扣除对应班次、席别和经过区段的占座人数。任何共享这些区段的查询都会读到更新后的库存。查票页可见时每 15 秒重新读取当前查询的余票，切回页面时也会刷新。
- 待支付订单可在上车日及以前支付，库存不足时保留在「等待支付」，乘车日已过的订单仍可查看。迁移 `0005` 将旧订单按原下单时间标为已支付，现有库存无需补扣。
- 本项目模拟全价票、学生优惠票、持证优待票、儿童优惠票和免票儿童申报。学生票按模拟全价的 75%，持证优待票和儿童优惠票按 50%。学生资格需满足每学年四次单程、规定区间和资质核验。持证优待票适用于残疾军人、伤残人民警察和国家综合性消防救援队伍残疾人员等规定证件持有人。新订单不再按金额满减。旧订单仍按历史实付金额展示。[12306 旅客运输规程](https://kyfw.12306.cn/otn/gonggao/saleTicketMeans.html) · [国铁集团优惠措施报道](https://www.cqn.com.cn/zgzlb/content/2025-09/11/content_9123093.htm)
- 儿童年龄按乘车日计算。每名持票成年人可提前申报一名未满 6 周岁且不单独占座的儿童。超过免票名额或单独占座的未满 6 周岁儿童，以及年满 6 周岁未满 14 周岁的儿童，须购买儿童优惠票。学生和持证资格由用户在实训中声明，系统未接入实名核验、跨订单优惠次数或实际公布票价。
- 查询结果页和订单填写页以课程项目库为参考。[课程项目库](resource/前端开发方向课程项目库.docx) · [实训课件](resource/前端项目开发实训指导课件.md) · [Vue 3 实训要求](<resource/前端项目实训要求（Vue 3 纯前端项目）.md>)

## 类图

```mermaid
classDiagram
    class User {
        +int id
        +string username
        +string id_number
        +string display_name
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
        +string seat_class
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
        +string ticket_type
        +int ticket_fen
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
        Recent([复用最近路线])
        Stops([查看沿途经停])
        Reserve([创建订单草稿])
        Submit([确认模拟订单])
        Passenger([校验乘客])
        Stock([校验并扣减余票])
        Price([计算订单金额])
        Insurance([添加保险])
        TicketType([按票种计算票价])
        Atlas([在地图查看乘车区间])
        Orders([查看已确认订单])
        Appearance([设置外观与转场])
    end
    Rider --- Login
    Rider --- Search
    Rider --- Reserve
    Rider --- Submit
    Rider --- Orders
    Rider --- Appearance
    Suggest -. "«extend»" .-> Search
    Filter -. "«extend»" .-> Search
    Recent -. "«extend»" .-> Search
    Stops -. "«extend»" .-> Search
    Submit -. "«include»" .-> Passenger
    Submit -. "«include»" .-> Stock
    Submit -. "«include»" .-> Price
    Insurance -. "«extend»" .-> Price
    Price -. "«include»" .-> TicketType
    Atlas -. "«extend»" .-> Orders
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
    Vue->>API: GET /rail-cities 加载目录
    Vue->>API: GET /trains 查询班次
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
    API->>DB: 读取上车时刻和区段库存
    alt 乘车日期已过或余票不足
        API-->>Vue: 409，提示重选
    else 可以预订
        API->>DB: 写入草稿及截止时间
        API-->>Vue: 草稿 ID
    end
    Rider->>Vue: 填写乘客并提交
    Vue->>API: POST /booking-drafts/{id}/submit
    API->>DB: 锁定草稿，查找已有订单
    alt 重复提交
        API-->>Vue: 返回已有订单
    else 草稿过期
        API-->>Vue: 410，请重新预订
    else 乘车日期已过
        API-->>Vue: 409，提示重选日期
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
- 查询使用车站与出发时间的联合索引，并分页聚合区段库存。提交按固定顺序锁定草稿和区段库存，同一事务写订单并扣库存。唯一草稿订单约束保证网络重试复用原订单。草稿超时返回 `410`，余票不足或乘车日期已过返回 `409`，数据库连接耗尽或暂时不可用返回 `503`。
- 铁路中转推荐可在独立查询服务里读取班次与车站数据，接收起终点、乘车日期、时间与价格权重，返回按权重排序的分段行程和换乘时间。线路可视化使用车站经纬度和经停顺序，统计可视化通过聚合接口取数。沿途 ETA 可由后续数据源写入班次经停记录的 `estimated_arrival_at`，保留计划时刻供对照。

## 验收

- 从受保护的查询地址进入，核对登录回跳、会话恢复和 URL 查询。检查快捷日期是否只选日期、最近路线是否按当天重查，以及清空后刷新是否仍为空。查询昨天的班次，核对经停可查看且预订按钮已禁用。
- 查询北京西至长沙南，使用 `G1` 核对经停。预订后刷新检查倒计时，确认后刷新检查原订单。打开铁路地图核对订单高亮和经停定位，切换深浅色检查地图视图是否保留。测试两种站内转场及系统的减少动态效果设置。
- 在新建的 `utf8mb4` 测试库运行集成测试，账号只授予该库权限，数据库名须以 `_test` 结尾。测试覆盖跨日查票、跨午夜拒绝旧草稿、草稿超时、订单隔离和票种计价。并发用例使用 30 份草稿争抢同班次两个相邻区段的 5 张余票，断言 5 单成功、25 单返回 `409`、两区段库存均为零，并验证重复提交只生成一张订单。运行时输出本机 ASGI 和 MySQL 的吞吐量与 P95 延迟。

  ```powershell
  cd backend
  $env:TEST_DATABASE_URL = 'mysql+aiomysql://railway_test:<密码>@127.0.0.1:3306/railway_12306_test?charset=utf8mb4'
  $env:DATABASE_URL = $env:TEST_DATABASE_URL
  ..\.venv\Scripts\python.exe -m alembic upgrade head
  ..\.venv\Scripts\python.exe -X utf8 -m pytest -q -s
  Remove-Item Env:DATABASE_URL, Env:TEST_DATABASE_URL
  ```
