# 大麦抢票脚本 V2.1

> **注意**: 本项目已停止维护。大部分购买方式已迁移至手机端，需配合抓包处理，暂无更新计划。

## 功能特性

- 支持账号密码、扫码、短信等多种登录方式
- 支持选座购买（指定价格下的座位）
- 支持通过配置文件或 Web 控制台进行配置
- 自动解析演出信息与票档
- 内置环境体检功能
- 实时日志查看

## 流程图

<img src="images/flow_chart.jpeg" width="50%" height="50%" />

## 环境要求

- Python 3.8+
- Chrome 浏览器
- ChromeDriver（需与 Chrome 版本匹配）

## 安装

1. 克隆项目
```shell
git clone <repository-url>
cd Automatic_ticket_purchase
```

2. 安装依赖
```shell
pip install -r requirements.txt
```

3. 下载 ChromeDriver
   - 访问 http://chromedriver.storage.googleapis.com/index.html
   - 下载与你的 Chrome 版本对应的 ChromeDriver
   - 将下载的文件放置在项目根目录，并按系统重命名：
     - Windows: `chromedriver_windows`
     - Linux: `chromedriver_linux`
     - macOS: `chromedriver_mac`

## 配置

在项目根目录创建 `config.json` 文件，参考 [config.example.json](config.example.json)：

```json
{
  "item_query": "",
  "login_id": "your_account",
  "login_password": "your_password",
  "item_id": 610820299671,
  "viewer": ["观演人姓名"],
  "buy_nums": 1,
  "ticket_price": 180,
  "driver_path": ""
}
```

**配置说明**：
- `item_id`: 演出商品 ID，从大麦网演出详情页获取 ![获取方法](images/item_id.png)
- `viewer`: 观演人列表，需与大麦网已填写的观演人一致
- `buy_nums`: 购买数量，需与观演人数量一致
- `ticket_price`: 指定票价
- `driver_path`: ChromeDriver 路径，留空则自动检测

## 使用方法

### 命令行模式

```shell
# 默认登录方式（账号密码）
python Automatic_ticket_purchase.py

# 扫码登录
python Automatic_ticket_purchase.py --mode qr

# 指定配置文件
python Automatic_ticket_purchase.py --config config.json

# 指定 ChromeDriver 路径
python Automatic_ticket_purchase.py --driver-path /path/to/chromedriver

# 环境体检（推荐运行前先执行）
python Automatic_ticket_purchase.py --doctor --config config.json
```

### Web 控制台模式

1. 启动 Web 服务
```shell
python web_console.py
```

2. 打开浏览器访问 [http://127.0.0.1:5050](http://127.0.0.1:5050)

3. 使用顺序：
   - 填写配置并保存
   - 点击"运行体检"检查环境
   - 点击"开始扫码"完成登录
   - 粘贴演出链接，点击"查询票档"
   - 选择票档和观演人后启动抢票

**Web 控制台功能**：
- 直接粘贴大麦演出链接自动解析
- 自动读取常用购票人
- 一键运行体检
- 实时查看运行日志
- 一键启动/停止抢票脚本

## 项目结构

```
Automatic_ticket_purchase/
├── Automatic_ticket_purchase.py  # 主程序
├── web_console.py                # Web 控制台
├── tools.py                      # 工具函数
├── signcode.js                   # 签名算法
├── config.example.json           # 配置示例
├── requirements.txt              # 依赖列表
├── templates/                    # Web 模板
├── static/                       # 静态资源
└── images/                       # 说明图片
```

## 常见问题

**Q: 体检时 `pc_param_parse` 检查失败？**
A: 说明大麦 PC 端页面/接口已变更，需要重新抓包或改造参数解析逻辑。

**Q: 如何获取商品 ID？**
A: 打开大麦网演出详情页，从 URL 中获取 `item_id` 参数，或直接粘贴链接到 Web 控制台自动解析。

## 免责声明

详见 [MIT License](LICENSE)，此仓库仅用于个人参考学习。如他人用本仓库代码用于商业用途（如黄牛），侵犯到大麦网利益等，作者不承担任何责任。
