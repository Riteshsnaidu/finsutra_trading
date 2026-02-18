# finsutra_trading/flask_app/utils/email_sender.py
from flask_mail import Mail, Message
from flask import current_app
import os

mail = Mail()

def init_email(app):
    mail.init_app(app)

def send_welcome_email(recipient_email, user_name):
    try:
        # Check if email is configured
        mail_username = current_app.config.get('MAIL_USERNAME')
        if not mail_username:
            print("❌ MAIL_USERNAME not configured in Flask app")
            return False

        msg = Message(
            subject='Welcome to Finsutra Trading Platform!',
            sender=mail_username,
            recipients=[recipient_email]
        )

        # HTML Email
        msg.html = f'''
        <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
            <h1 style="color: #007bff;">Welcome to Finsutra Trading, {user_name}!</h1>
            <p>Your account has been successfully created.</p>

            <div style="text-align: center; margin: 30px 0;">
                <a href="{current_app.config.get('APP_URL', '')}/client_dashboard" 
                   style="padding: 12px 30px; background: #007bff; color: white; 
                          text-decoration: none; border-radius: 5px;">
                    Go to Dashboard
                </a>
            </div>
        </div>
        '''

        mail.send(msg)
        print(f"✅ Welcome email sent to {recipient_email}")
        return True

    except Exception as e:
        print(f"❌ Email sending failed: {e}")
        return False

def send_reset_email(recipient_email, reset_token):
    """Send password reset email"""
    try:
        mail_username = current_app.config.get('MAIL_USERNAME')
        if not mail_username:
            print("❌ MAIL_USERNAME not configured")
            return False

        reset_link = f"{current_app.config.get('APP_URL', '')}/auth/reset-password/{reset_token}"

        msg = Message(
            subject='FINSUTRA - Password Reset Request',
            sender=mail_username,
            recipients=[recipient_email]
        )

        msg.html = f'''
        <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
            <h2 style="color: #007bff;">Password Reset Request</h2>
            <p>You requested a password reset for your FINSUTRA account.</p>

            <div style="text-align: center; margin: 30px 0;">
                <a href="{reset_link}" 
                   style="padding: 12px 30px; background: #28a745; color: white; 
                          text-decoration: none; border-radius: 5px;">
                    Reset Password
                </a>
            </div>

            <p>Or copy this link: <code>{reset_link}</code></p>
            <p>This link will expire in 1 hour.</p>

            <p style="color: #666; font-size: 12px;">
                If you didn't request this, please ignore this email.
            </p>
        </div>
        '''

        mail.send(msg)
        print(f"✅ Reset email sent to {recipient_email}")
        return True

    except Exception as e:
        print(f"❌ Reset email failed: {e}")
        return False