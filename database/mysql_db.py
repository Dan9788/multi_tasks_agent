import re
from datetime import datetime

from dotenv import load_dotenv
import os
import pymysql
from pymysql import Error
from pymysql.cursors import DictCursor

load_dotenv()

class MysqlDB:
    def __init__(self):
        """
        初始化数据库连接
        配置从.env文件读取
        """
        self.host = os.getenv("MYSQL_HOST")
        self.port = int(os.getenv("MYSQL_PORT"))
        self.user = os.getenv("MYSQL_USER")
        self.password = os.getenv("MYSQL_PASSWORD")
        self.database = os.getenv("MYSQL_DB")
        self.charset = os.getenv("MYSQL_CHARSET")
        # 建立连接
        self.connection = self._get_connection()

    def _get_connection(self):
        """
        创建数据库连接（私有方法）
        """
        config = {
            "host": self.host,
            "port": self.port,
            "user": self.user,
            "password": self.password,
            "database": self.database,
            "charset": self.charset,
            "cursorclass": DictCursor
        }
        connection = pymysql.connect(**config)
        return connection

    def _ensure_connection(self):
        """如果连接断开，自动重连"""
        try:
            self.connection.ping(reconnect=True)
        except:
            self.connection = self._get_connection()
    # 执行SQL
    def execute(self,sql,params=None):
        self._ensure_connection()
        with self.connection.cursor() as cursor:
            cursor.execute(sql,params)
        self.connection.commit()
    # 查询单条
    def query_one(self,sql,params=None):
        self._ensure_connection()
        with self.connection.cursor() as cursor:
            cursor.execute(sql,params)
            return cursor.fetchone()
    # 查询多条
    def query_all(self,sql,params=None):
        self._ensure_connection()
        with self.connection.cursor() as cursor:
            cursor.execute(sql,params)
            return cursor.fetchall()



    # ================ 核心方法：添加子任务 =====================
    def add_sub_task(self,task_id:str,sub_task_id:str,content:str,tool:str):
        """
        把拆解后的子任务存入数据库
        :param task_id: 父任务id（唯一）
        :param sub_task_id 子任务id
        :param content: 子任务内容
        :param tool: 工具

        :return:
        """
        self._ensure_connection()
        sql = """
        INSERT INTO sub_tasks (task_id,content,tool,status,create_time,sub_task_id,event_id) VALUES (%s,%s,%s,%s,%s,%s,%s)
        """
        current_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        status = 0 # 0=未执行
        event_id = None


        self.execute(sql, (task_id,content,tool,status,current_time,sub_task_id,event_id))


    # ================ 核心方法：更新任务状态 ===================
    def update_sub_task_status(self,task_id:str,content:str,status:int):
        """
        Agent执行完子任务后，更新子任务状态
        :param task_id: 父任务id
        :param content: 子任务内容（用于定位）
        :param status: 0未执行 1执行中 2已完成 3失败
        """

        sql = """
        UPDATE sub_tasks SET status = %s WHERE task_id = %s AND content = %s
        """

        self.execute(sql, (status, task_id, content))


    # ================ 核心方法：根据任务id查询所有子任务 =====================
    def get_sub_tasks_by_task_id(self,task_id:str):
        """查询一个父任务下的所有子任务"""

        sql = """SELECT * FROM sub_tasks WHERE task_id = %s ORDER BY create_time ASC"""

        return self.query_all(sql, (task_id,))

    # ================ 更新event_id =====================
    def save_event_id(self,sub_task_id,event_id,event_title=None):

        sql = """
        UPDATE sub_tasks SET event_id = %s, event_title = %s WHERE sub_task_id = %s
        """

        self.execute(sql,(event_id,event_title,sub_task_id))




    # ================ 根据用户的日程内容匹配查找event_id(用于删除) =====================
    def get_event_id(self, content):
        self._ensure_connection()
        # match = re.search(r'["""](.+?)["""]',content)
        # if match:
        #     event_title = match.group(1).strip()
        sql = """
              SELECT event_id
              FROM sub_tasks
              WHERE event_title = %s
              ORDER BY create_time DESC LIMIT 1 \
              """

        row = self.query_one(sql, (content,))

        if row:
            return row["event_id"]

        return None





    # ================ 关闭连接 =====================
    def close(self):
        self.connection.close()