# 爱马仕包包价格查询 - 使用示例

## 快速开始

### 1. 安装依赖
```bash
pip install requests
```

### 2. 基础查询
```bash
# 查询 Birkin 25 所有款式
python scripts/query_bag_price.py --model "BK25"

# 查询 Kelly 25 Togo 皮革
python scripts/query_bag_price.py --model "凯利25" --leather "togo"

# JSON 格式输出
python scripts/query_bag_price.py --model "BK25" --format json
```

### 3. 增强版查询
```bash
# 查询 Birkin 25 包含特定信息的款式
python scripts/query_bag_price_enhanced.py --model "BK25" --filter "box"

# 查看详细解析信息
python scripts/query_bag_price_enhanced.py --model "BK25" --verbose

# 多条件查询
python scripts/query_bag_price_enhanced.py --model "BK25" --leather "togo" --filter "swift"
```

## 常见查询场景

### 场景1：客户询问 Birkin 25 价格
```bash
python scripts/query_bag_price.py --model "birkin25"
```

### 场景2：客户指定皮革类型
```bash
python scripts/query_bag_price.py --model "BK25" --leather "togo"
```

### 场景3：客户询问特定规格（如大象灰金扣）
```bash
# 首先查看有哪些额外信息
python scripts/query_bag_price_enhanced.py --model "BK25" --verbose

# 然后根据额外信息搜索
python scripts/query_bag_price_enhanced.py --model "BK25" --filter "box"
```

### 场景4：价格范围查询
```bash
# 查询 1000-1500 美元之间的包包
python scripts/query_bag_price.py --list --min-price 1000 --max-price 1500
```

### 场景5：列出所有 Birkin 系列
```bash
python scripts/query_bag_price.py --list --filter "birkin"
```

## 在 Hermes Agent 中集成

### 方法1：直接调用脚本
```bash
# 在 Hermes Agent 对话中
python /root/.hermes/skills/luxury-goods/hermes-bag-price-check/scripts/query_bag_price.py --model "BK25"
```

### 方法2：创建快捷命令
```bash
# 创建别名
alias bag-price="python /root/.hermes/skills/luxury-goods/hermes-bag-price-check/scripts/query_bag_price.py"

# 使用别名
bag-price --model "凯利25"
```

### 方法3：集成到对话流程
当用户询问包包价格时，可以：
1. 识别用户询问的型号和规格
2. 调用相应的查询脚本
3. 返回格式化结果

## 数据更新

### 如何更新价格
1. 直接修改 Google Sheets 表格
2. 脚本会自动获取最新数据

### 如何添加新包包
在 Google Sheets 表格中添加新行，包含：
- 品类（中文型号）
- Style（英文型号）
- Leather（皮革类型）
- Price$（价格）
- 其他信息（颜色、五金等，放在第5列及以后）

## 故障排除

### 问题1：搜索无结果
**解决方案**：
- 尝试使用中文和英文的不同名称
- 使用 `--verbose` 参数查看数据解析情况
- 检查 Google Sheets 表格格式

### 问题2：无法获取数据
**解决方案**：
- 检查网络连接
- 确认 Google Sheets 表格是公开可访问的
- 使用 `curl` 测试链接是否有效

### 问题3：数据不完整
**解决方案**：
- 检查表格列数是否一致
- 确保没有空行影响解析
- 使用增强版脚本查看额外信息

## 扩展功能建议

### 1. 添加库存查询
如果库存信息也在表格中，可以扩展脚本支持库存查询。

### 2. 添加图片链接
可以在表格中添加图片链接列，脚本返回时包含图片信息。

### 3. 支持更多查询条件
如尺寸、年份、稀有度等。

### 4. 创建 Web API
将脚本封装为 Web API，方便其他系统调用。