# 快速使用指南

## 安装依赖
```bash
pip install requests
```

## 基本用法

### 1. 查询Birkin 25所有款式
```bash
python scripts/query_bag_price.py --model "birkin25"
```

### 2. 查询Kelly 25 Togo皮革
```bash
python scripts/query_bag_price.py --model "kelly25" --leather "togo"
```

### 3. 使用中文查询
```bash
python scripts/query_bag_price.py --model "凯利25"
python scripts/query_bag_price.py --model "铂金25" --leather "togo"
```

### 4. JSON格式输出
```bash
python scripts/query_bag_price.py --model "BK25" --format json
```

### 5. 列出所有Birkin系列
```bash
python scripts/query_bag_price.py --list --filter "birkin"
```

### 6. 列出价格在1000-2000美元之间的包包
```bash
python scripts/query_bag_price.py --list --min-price 1000 --max-price 2000
```

## 在Hermes Agent中使用

当需要查询包包价格时，可以直接调用这个skill：

```bash
# 加载skill
skill_view hermes-bag-price-check

# 执行查询
python /root/.hermes/skills/luxury-goods/hermes-bag-price-check/scripts/query_bag_price.py --model "BK25"
```

## 常见问题

### Q: 如何更新价格数据？
A: 直接修改Google Sheets表格，脚本会自动获取最新数据。

### Q: 搜索不到结果怎么办？
A: 尝试使用中文或英文的不同名称，如"BK25"、"Birkin-25"、"铂金25"。

### Q: 如何添加新的包包型号？
A: 在Google Sheets表格中添加新行，包含品类、Style、Leather、Price$四列数据。

### Q: 脚本无法运行？
A: 确保已安装requests库：`pip install requests`