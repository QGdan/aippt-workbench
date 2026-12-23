# 模板字体准备

字体文件只适用于本机现有私有模板包，保存在 `.aippt/template-packs/fonts/`，不随源码或通用发行包分发。来源、字体内部名称、SHA-256、字形数和 OS/2 嵌入标志记录在 `font-manifest.json`。

运行 `workflow/install-template-fonts.ps1` 会将已核验字体安装到当前 Windows 用户字体目录并登记 HKCU；安装后新启动的 WPS/PowerPoint 可读取这些字体。脚本不会修改 PPTX、嵌入字体或替换模板字形。`workflow/install-template-fonts.ps1 -Uninstall` 只移除本脚本登记且哈希仍匹配的字体。

夸克精确检索未找到绿金模板引用的“逐浪帅宋斜楷体”；该字族暂记缺源，原模板文字不改用替代字体。蓝金原件其他未适配页使用的 Aa 装饰字体也未找到，当前八个已声明适配页未依赖该字体。
