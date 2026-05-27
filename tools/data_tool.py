import os
import json
import pandas as pd
from datetime import datetime

import pymysql
from dotenv import load_dotenv

load_dotenv()

class DataTool:
    def __init__(self):
        """初始化MySQL连接（真实业务库）"""
        self.host = os.getenv("BUSINESS_DB_HOST")
        self.user = os.getenv("BUSINESS_DB_USER")
        self.password = os.getenv("BUSINESS_DB_PASSWORD")
        self.database = os.getenv("BUSINESS_DB_NAME")

        self.connection = None
        self._connect()

    def _connect(self):
        """创建数据库连接"""
        try:
            self.connection = pymysql.connect(
                host=self.host,
                user=self.user,
                password=self.password,
                database=self.database,
                charset='utf8mb4',
                cursorclass=pymysql.cursors.DictCursor
            )
            print("数据工具：MySQL连接成功")
        except Exception as e:
            print(f"数据库连接失败：{str(e)}")

    def _ensure_connected(self):
        """自动重连"""
        try:
            self.connection.ping(reconnect=True)
        except:
            self._connect()

    # =============== 真实查询数据库 ================
    def query_quarter_data(self,quarter:str):
        """按季度查询真实运营数据"""
        self._ensure_connected()
        sql = """SELECT * FROM operation_data WHERE quarter = %s"""

        with self.connection.cursor() as cursor:
            cursor.execute(sql, (quarter,))
            return cursor.fetchone()

    # =============== 生成报表 ================
    def generate_report(self,data):
        if not data:
            return "未查询到数据"
        report = f"""
        【{data["quarter"]} 季度运营报表】
        总用户数：{data['user_count']}人
        总订单数：{data['order_count']}单
        总营收：{data['revenue']}元
        订单成功率：{data['success_rate']}
        更新时间：{data['update_time']}
        """
        return report.strip()

    # =============== 导出Excel ================
    def export_excel(self,quarter):
        data = self.query_quarter_data(quarter)
        if not data:
            return False,"无数据"
        try:
            df = pd.DataFrame([data])
            filename=rf"D:\PyCharm\PycharmProjects\multi_tasks_agent\export_docs\{quarter}_运营报表.xlsx"
            df.to_excel(filename,index=False)
            return True,filename
        except Exception as e:
                return False,str(e)

    # =============== Agent 调用入口 ================
    def query_data(self,task_content:str):
        """Agent自动识别任务"""
        if "Q1" in task_content:
            quarter = "Q1"
        elif "Q2" in task_content:
            quarter = "Q2"
        elif "Q3" in task_content:
            quarter = "Q3"
        elif "Q4" in task_content:
            quarter = "Q4"
        else:
            return "未识别季度，请输入 Q1-Q4",""


        file_path = ""
        # 生成Excel
        if "导出" in task_content or "Excel" in task_content:
            ok,path = self.export_excel(quarter)
            if ok:
                file_path = path
                print(f"报表导出成功：{path}")
            else:
                print(f"导出失败：{path}")

        data = self.query_quarter_data(quarter)
        return self.generate_report(data),file_path



# =============== 测试 ================
if __name__ == "__main__":
    tool = DataTool()
    print(tool.query_data("查询Q3运营数据并导出"))