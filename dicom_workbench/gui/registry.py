"""已有功能列表，按首页显示顺序。

新增功能：在 tools/ 下建目录，写 processor.py（继承 core.job.Job，可单独测试）
和 ui.py（继承 gui.pages.ReviewBase，定义 TOOL），然后加到下面的列表。
"""
from ..tools.mosaic.ui import TOOL as MOSAIC
from ..tools.uid_remap.ui import TOOL as UID_REMAP

TOOLS = [MOSAIC, UID_REMAP]
