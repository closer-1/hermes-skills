---
name: facebook-advertising-handbook
description: Facebook广告学习手册 - 311页全面指南，包含Facebook广告发布、创建、受众定位、版位选择等完整教程
version: 1.0.0
author: JKite (通过Hermes Agent整理)
license: MIT
metadata:
  hermes:
    tags: [facebook, advertising, marketing, social-media, tutorial, chinese]
    related_skills: [instagram-content-extraction-workflow, social-media]
    source: https://drive.google.com/file/d/1-eSR8pGHmX1WG2EzAXpAZ-wAnI3ku9Q-/view
---

# Facebook广告学习手册

## 基本信息
- **标题**: Facebook学习手册(新)
- **作者**: JKite
- **页数**: 311页
- **创建时间**: 2024年10月16日 09:44:13
- **来源**: Veryfb - 每天必上的Facebook论坛
- **文件大小**: 12.27 MB
- **原始文件**: [Google Drive链接](https://drive.google.com/file/d/1-eSR8pGHmX1WG2EzAXpAZ-wAnI3ku9Q-/view)

## 文档概述
这是一份全面的Facebook广告营销教程手册，专为中文用户编写，涵盖Facebook广告的所有方面。

## 主要章节结构

### 第一部分：广告发布基本信息 (第5-34页)
1. **Facebook广告发布简介**
   - 1.1.1、准备在Facebook上发布广告
   - 1.1.2、广告系列架构
   - 1.1.3、通过主页发布广告
2. **广告目标** (第8页)
3. **广告发布政策** (第16页)
4. **全新Facebook广告功能** (第33页)
5. **广告条款术语表** (第34页)

### 第二部分：创建广告 (第50-163页)
1. **广告创建工具** (第50页)
2. **在主页创建广告** (第50页)
   - 2.2.1、面向更多用户营销
   - 2.2.2、推广主页
   - 2.2.3、推广网站
   - 2.2.4、速推帖子
   - 2.2.5、行动号召
   - 2.2.6、创建优惠
   - 2.2.7、店铺版块
   - 2.2.8、Pages Messaging
3. **在广告管理工具中创建广告** (第87页)
   - 2.3.1、广告管理工具基本信息
   - 2.3.2、使用广告管理工具创建广告
4. **在Power Editor中创建广告** (第110页)
   - 2.4.1、Power Editor基本信息
   - 2.4.2、创建广告和广告系列
   - 2.4.3、Power Editor最佳实践指南
5. **广告受众** (第124页)
   - 2.5.1、受众定位选项
   - 2.5.2、客户名单自定义受众
   - 2.5.3、网站自定义受众
   - 2.5.4、互动自定义受众
   - 2.5.5、类似受众
6. **广告版位** (第149页)
   - 2.6.1、版位基本信息
   - 2.6.2、Instagram广告和业务工具
   - 2.6.3、Audience Network
7. **广告创意** (第163页)
   - 2.7.1、图片广告
   - 2.7.2、视频广告
   - 2.7.3、利用轮播广告宣传
   - 2.7.4、Canvas广告
   - 2.7.5、预算、竞价和排期

## 关键内容亮点

### 广告发布基础
- Facebook广告发布完整流程
- 广告系列架构设计
- 通过主页发布广告的步骤
- 广告目标选择策略

### 广告创建工具
- 多种广告创建工具对比
- 主页广告创建详细步骤
- 广告管理工具使用指南
- Power Editor高级功能

### 受众定位
- 精准受众定位选项
- 自定义受众创建方法
- 类似受众扩展技巧
- 互动受众优化策略

### 广告创意与版位
- 图片、视频、轮播广告制作
- Canvas广告创建
- Instagram广告投放
- Audience Network利用
- 预算、竞价和排期优化

## 使用场景
1. **新手学习**: 完整的Facebook广告入门教程
2. **营销参考**: 广告策略和最佳实践参考
3. **操作指南**: 具体工具使用步骤指导
4. **问题解决**: 常见广告问题解决方案

## 如何访问
- 原始PDF文件: 通过Google Drive链接访问
- 本地副本: 已下载到`/root/downloaded_file` (12.27MB)
- 使用PyPDF2库提取文本内容

## 提取工具
```python
import PyPDF2

def extract_facebook_handbook_content(pdf_path):
    """提取Facebook学习手册内容"""
    with open(pdf_path, "rb") as file:
        pdf_reader = PyPDF2.PdfReader(file)
        
        print(f"总页数: {len(pdf_reader.pages)}")
        print(f"标题: {pdf_reader.metadata.get('/Title', 'N/A')}")
        
        # 提取特定页面
        for i in range(min(10, len(pdf_reader.pages))):
            page = pdf_reader.pages[i]
            text = page.extract_text()
            if text.strip():
                print(f"\n=== 第{i+1}页 ===")
                print(text[:500])
```

## 注意事项
1. 文档为中文内容，专为中国市场编写
2. 包含最新的Facebook广告功能（截至2024年10月）
3. 文件较大，建议需要时提取特定章节
4. 版权属于原作者JKite，仅供学习参考

## 相关资源
- Veryfb论坛: 每天必上的Facebook论坛
- Facebook官方文档: 广告管理工具帮助中心
- Instagram广告指南: 与Facebook广告整合