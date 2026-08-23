import asyncio
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Optional, List
import aiosmtplib
from app.config import get_settings

settings = get_settings()


class EmailService:
    """Service for sending email notifications."""
    
    def __init__(self):
        self.host = settings.SMTP_HOST
        self.port = settings.SMTP_PORT
        self.user = settings.SMTP_USER
        self.password = settings.SMTP_PASSWORD
        self.from_addr = settings.SMTP_FROM
    
    async def send_email(
        self,
        to: str,
        subject: str,
        html_body: str,
        text_body: Optional[str] = None
    ) -> bool:
        """Send an email asynchronously."""
        if not self.user or not self.password:
            # Email not configured, skip sending
            print(f"[Email] Would send to {to}: {subject}")
            return True
        
        message = MIMEMultipart("alternative")
        message["From"] = self.from_addr
        message["To"] = to
        message["Subject"] = subject
        
        if text_body:
            message.attach(MIMEText(text_body, "plain"))
        message.attach(MIMEText(html_body, "html"))
        
        try:
            await aiosmtplib.send(
                message,
                hostname=self.host,
                port=self.port,
                username=self.user,
                password=self.password,
                start_tls=True
            )
            return True
        except Exception as e:
            print(f"[Email] Failed to send email: {e}")
            return False
    
    async def send_capsule_unlocked(
        self,
        to: str,
        username: str,
        capsule_preview: str
    ) -> bool:
        """Send notification when a capsule is unlocked."""
        subject = "🔓 Your TimeCapsule has been unlocked!"
        html = f"""
        <html>
        <body style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
            <h2 style="color: #4285F4;">TimeCapsule Unlocked! ⏰</h2>
            <p>Hello {username},</p>
            <p>A message from your past self has been revealed!</p>
            <div style="background: #f8f9fa; padding: 20px; border-radius: 8px; margin: 20px 0;">
                <p style="font-style: italic;">"{capsule_preview[:200]}..."</p>
            </div>
            <p><a href="{settings.APP_URL}/capsules" style="background: #4285F4; color: white; padding: 10px 20px; text-decoration: none; border-radius: 24px;">View Capsule</a></p>
        </body>
        </html>
        """
        return await self.send_email(to, subject, html)
    
    async def send_poll_results(
        self,
        to: str,
        username: str,
        poll_question: str,
        winner_option: str
    ) -> bool:
        """Send notification when poll results are in."""
        subject = "📊 Your prediction poll has closed!"
        html = f"""
        <html>
        <body style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
            <h2 style="color: #34A853;">Poll Results Are In! 📊</h2>
            <p>Hello {username},</p>
            <p>The prediction poll has closed!</p>
            <div style="background: #f8f9fa; padding: 20px; border-radius: 8px; margin: 20px 0;">
                <p><strong>Question:</strong> {poll_question}</p>
                <p><strong>Result:</strong> {winner_option}</p>
            </div>
            <p><a href="{settings.APP_URL}/polls" style="background: #4285F4; color: white; padding: 10px 20px; text-decoration: none; border-radius: 24px;">View Results</a></p>
        </body>
        </html>
        """
        return await self.send_email(to, subject, html)
    
    async def send_new_message(
        self,
        to: str,
        username: str,
        sender_name: str,
        message_preview: str
    ) -> bool:
        """Send notification for new message."""
        subject = f"💬 New message from {sender_name}"
        html = f"""
        <html>
        <body style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
            <h2 style="color: #4285F4;">New Message 💬</h2>
            <p>Hello {username},</p>
            <p><strong>{sender_name}</strong> sent you a message:</p>
            <div style="background: #f8f9fa; padding: 20px; border-radius: 8px; margin: 20px 0;">
                <p>{message_preview[:200]}</p>
            </div>
            <p><a href="{settings.APP_URL}/messages" style="background: #4285F4; color: white; padding: 10px 20px; text-decoration: none; border-radius: 24px;">Reply</a></p>
        </body>
        </html>
        """
        return await self.send_email(to, subject, html)


# Singleton instance
email_service = EmailService()
