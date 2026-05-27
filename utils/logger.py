import logging
import os
from datetime import datetime

# 日志目录
LOG_DIR = "logs"
if not os.path.exists(LOG_DIR):
    os.mkdir(LOG_DIR)

# 日志文件
log_filename = os.path.join(LOG_DIR, f"{datetime.now().strftime('%Y-%m-%d')}.log")

# ===================== 【核心修复】 =====================
# 1. 获取 logger
logger = logging.getLogger("multi-task-agent")

# 2. 清空已存在的 handler（防止重复）
logger.handlers.clear()

# 3. 设置级别
logger.setLevel(logging.INFO)

# 4. 格式
formatter = logging.Formatter(
    "%(asctime)s | %(levelname)s | %(filename)s:%(lineno)d | %(message)s"
)

# 5. 文件 handler
file_handler = logging.FileHandler(log_filename, encoding="utf-8")
file_handler.setFormatter(formatter)
logger.addHandler(file_handler)

# 6. 控制台 handler
console_handler = logging.StreamHandler()
console_handler.setFormatter(formatter)
logger.addHandler(console_handler)

# 7. 禁止向上传递（避免重复打印）
logger.propagate = False