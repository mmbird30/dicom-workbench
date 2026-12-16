"""已有功能列表，按首页显示顺序。

新增功能：在 tools/ 下建目录，写 processor.py（继承 core.job.Job，可单独测试）
和 ui.py（继承 gui.pages.ReviewBase，定义 TOOL），然后加到下面的列表。
只有一个功能时不显示首页，启动直接进入该功能。
"""
from ..tools.mosaic.ui import TOOL as MOSAIC
from ..tools.uid_remap.ui import TOOL as UID_REMAP

# Mosaic 拆分客户暂不需要，先隐藏（代码与测试保留）；恢复时加回列表即可
TOOLS = [UID_REMAP]
__all__ = ["MOSAIC", "UID_REMAP", "TOOLS"]
