from django.db import models
from django.contrib.auth.models import User
import pyotp

class Command(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    payload = models.JSONField(null=True, blank=True)   # якщо хочеш JSON
    payload_raw = models.TextField(null=True, blank=True)  # hex dump
    confirmed_users = models.ManyToManyField(User, blank=True)
    status = models.CharField(max_length=20, default='pending')  # pending/sent/denied

    def is_ready(self):
        return self.confirmed_users.count() >= 2

    def __str__(self):
        return f"Command {self.id} ({self.status})"

class PLCConfig(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    host = models.CharField(max_length=100, default='127.0.0.1')
    port = models.IntegerField(default=1502)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.username} → {self.host}:{self.port}"

class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    otp_secret = models.CharField(max_length=32, default=pyotp.random_base32)
    is_2fa_enabled = models.BooleanField(default=False)

    def __str__(self):
        return f"Profile of {self.user.username}"

    def get_qr_uri(self):
        """
        Повертає URI для Google Authenticator (для QR-коду)
        """
        return pyotp.totp.TOTP(self.otp_secret).provisioning_uri(
            name=self.user.username,
            issuer_name="SCADA Proxy"
        )