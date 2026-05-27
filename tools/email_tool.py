import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.application import MIMEApplication
from dotenv import load_dotenv
import os

load_dotenv()

class EmailTool:
    def __init__(self):
        # 配置邮件服务器（qq邮箱）
        self.smtp_server = "smtp.qq.com"
        self.smtp_port = 465
        self.sender_email = os.getenv("SENDER_EMAIL")
        self.sender_password = os.getenv("SENDER_PASSWORD")

    def send_email(self,receiver_email:str,subject:str,content:str)->bool:
        """纯文本发送邮件（你原来的方法，保留不变）"""
        try:
            msg = MIMEMultipart()
            msg["From"] = self.sender_email
            msg["To"] = receiver_email
            msg["Subject"] = subject
            msg.attach(MIMEText(content, "plain","utf-8"))

            with smtplib.SMTP_SSL(self.smtp_server,self.smtp_port) as server:
                server.login(self.sender_email,self.sender_password)
                server.send_message(msg)
            print(f"邮件已发送至：{receiver_email}")
            return True
        except Exception as e:
            print(f"邮件发送失败：{str(e)}")
            return False

    def send_email_with_attach(self, receiver_email:str, subject:str, content:str, file_path:str)->bool:
        """
        发送邮件 + 携带Excel附件
        """
        try:
            msg = MIMEMultipart()
            msg["From"] = self.sender_email
            msg["To"] = receiver_email
            msg["Subject"] = subject

            # 正文
            msg.attach(MIMEText(content, "plain", "utf-8"))

            # 添加附件
            with open(file_path, "rb") as f:
                attach = MIMEApplication(f.read())
                attach.add_header("Content-Disposition", "attachment", filename=os.path.basename(file_path))
                msg.attach(attach)

            # 发送
            with smtplib.SMTP_SSL(self.smtp_server, self.smtp_port) as server:
                server.login(self.sender_email, self.sender_password)
                server.send_message(msg)

            print(f"带附件邮件发送成功，附件：{os.path.basename(file_path)}")
            return True
        except Exception as e:
            print(f"带附件邮件发送失败：{str(e)}")
            return False

# 测试
if __name__ == "__main__":
    email_tool = EmailTool()
