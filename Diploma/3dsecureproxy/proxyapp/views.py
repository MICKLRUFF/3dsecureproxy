from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse, HttpResponse
from rest_framework import viewsets, permissions
from rest_framework.decorators import action
from rest_framework.response import Response
from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth import authenticate, login as auth_login
from django.contrib.auth.models import User


import pyotp
import json
import qrcode
import io

from .models import Command, UserProfile, PLCConfig
from .serializers import CommandSerializer
from .tasks import send_to_plc

# ===========================
# Універсальна функція перевірки OTP
# ===========================
def verify_user_otp(user, code):
    """
    Перевіряє OTP користувача.
    Повертає True, якщо код правильний, False інакше.
    """
    try:
        profile = UserProfile.objects.get(user=user)
        if not profile.otp_secret or profile.otp_secret.strip() == "":
            return False
        totp = pyotp.TOTP(profile.otp_secret)
        return totp.verify(str(code).strip(), valid_window=1)
    except UserProfile.DoesNotExist:
        return False
# ===========================
# ViewSet для API підтвердження команд
# ===========================
class CommandViewSet(viewsets.ModelViewSet):
    queryset = Command.objects.all().order_by('-created_at')
    serializer_class = CommandSerializer
    permission_classes = [permissions.IsAuthenticated]

    @action(detail=True, methods=['post'])
    def confirm(self, request, pk=None):
        cmd = self.get_object()
        if request.user in cmd.confirmed_users.all():
            return Response({'detail': 'Already confirmed by this user'}, status=400)

        code = request.data.get("otp")
        if not code or not code.isdigit() or len(str(code)) != 6:
            return Response({'detail': 'Invalid OTP format'}, status=400)

        if not verify_user_otp(request.user, code):
            return Response({'detail': '❌ Invalid or expired 2FA code'}, status=400)

        cmd.confirmed_users.add(request.user)
        if cmd.is_ready() and cmd.status == 'pending':
            send_to_plc(cmd)
            cmd.status = 'sent'
        cmd.save()
        return Response({'detail': '✅ Command confirmed successfully'})

# ===========================
# Веб-перевірка команд
# ===========================
@login_required
def confirm_command(request, pk):
    cmd = get_object_or_404(Command, pk=pk)
    profile = get_object_or_404(UserProfile, user=request.user)

    if not profile.otp_secret or profile.otp_secret.strip() == "":
        messages.error(request, "❌ 2FA не налаштована. Спочатку налаштуйте Google Authenticator.")
        return redirect("enable_2fa")

    if request.method == "POST":
        code = request.POST.get("code", "").strip()
        if not code.isdigit() or len(code) != 6:
            messages.error(request, "❌ Код повинен містити 6 цифр")
            return render(request, "confirm_command.html", {"command": cmd})

        if not verify_user_otp(request.user, code):
            messages.error(request, "❌ Невірний код 2FA. Спробуй ще раз.")
            return render(request, "confirm_command.html", {"command": cmd})

        cmd.confirmed_users.add(request.user)
        if cmd.is_ready() and cmd.status == "pending":
            send_to_plc(cmd)
            cmd.status = "sent"
        cmd.save()
        messages.success(request, "✅ Команду успішно підтверджено.")
        return redirect("dashboard")

    return render(request, "confirm_command.html", {"command": cmd})

# ===========================
# API для підтвердження команд через POST
# ===========================
@csrf_exempt
@login_required
def confirm_command_api(request, cmd_id):
    if request.method != "POST":
        return JsonResponse({"detail": "Invalid method"}, status=405)

    try:
        data = json.loads(request.body)
        code = str(data.get("otp", "")).strip()
        if not code.isdigit() or len(code) != 6:
            return JsonResponse({"detail": "Invalid OTP format"}, status=400)

        cmd = get_object_or_404(Command, pk=cmd_id)

        if not verify_user_otp(request.user, code):
            return JsonResponse({"detail": "❌ Invalid or expired 2FA code"}, status=400)

        cmd.confirmed_users.add(request.user)
        if cmd.is_ready() and cmd.status == 'pending':
            send_to_plc(cmd)
            cmd.status = 'sent'
        cmd.save()

        return JsonResponse({"detail": "✅ Command confirmed successfully"})

    except Exception as e:
        return JsonResponse({"detail": f"Server error: {str(e)}"}, status=500)

# ===========================
# Список команд
# ===========================
@login_required
def command_list(request):
    commands = Command.objects.all().order_by('-created_at')
    return render(request, 'command_list.html', {'commands': commands})

# ===========================
# Оновлення PLC
# ===========================
@login_required
def update_plc_config(request):
    plc_config, _ = PLCConfig.objects.get_or_create(user=request.user)

    if request.method == 'POST':
        host = request.POST.get('host')
        port = request.POST.get('port')
        if host and port:
            try:
                port = int(port)
                plc_config.host = host
                plc_config.port = port
                plc_config.save()
                messages.success(request, "✅ PLC configuration updated successfully.")
            except ValueError:
                messages.error(request, "❌ Invalid port number.")
        return redirect('dashboard')

    return render(request, 'proxyapp/update_plc_config.html', {'plc_config': plc_config})

# ===========================
# Налаштування 2FA
# ===========================
@login_required
def enable_2fa(request):
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    if not profile.otp_secret:
        profile.otp_secret = pyotp.random_base32()
        profile.save()

    qr_uri = pyotp.TOTP(profile.otp_secret).provisioning_uri(
        name=request.user.username,
        issuer_name="SCADA Proxy"
    )
    return render(request, "enable_2fa.html", {"qr_uri": qr_uri})

@login_required
def verify_2fa(request):
    if request.method == "POST":
        token = request.POST.get("token")
        profile = UserProfile.objects.get(user=request.user)
        totp = pyotp.TOTP(profile.otp_secret)
        if totp.verify(token):
            profile.is_2fa_enabled = True
            profile.save()
            messages.success(request, "✅ Двофакторну автентифікацію увімкнено!")
            return redirect("dashboard")
        else:
            messages.error(request, "❌ Невірний код, спробуй ще раз.")
    return redirect("enable_2fa")

@login_required
def qr_code(request):
    profile = UserProfile.objects.get(user=request.user)
    qr_uri = pyotp.TOTP(profile.otp_secret).provisioning_uri(
        name=request.user.username,
        issuer_name="SCADA Proxy"
    )
    img = qrcode.make(qr_uri)
    buf = io.BytesIO()
    img.save(buf)
    buf.seek(0)
    return HttpResponse(buf.getvalue(), content_type="image/png")

# ===========================
# Логін з підтримкою 2FA
# ===========================
def login_view(request):
    form = AuthenticationForm(request, data=request.POST or None)

    if request.method == "POST":
        username = request.POST.get("username")
        password = request.POST.get("password")
        user = authenticate(request, username=username, password=password)

        if user is None:
            messages.error(request, "❌ Невірний логін або пароль")
            return render(request, "registration/login.html", {"form": form})

        profile, _ = UserProfile.objects.get_or_create(user=user)

        # Якщо увімкнена 2FA → редірект на сторінку введення коду
        if profile.otp_secret:
            request.session["2fa_user_id"] = user.id
            return redirect("login_2fa")

        # Якщо 2FA відсутня → одразу логін
        auth_login(request, user)
        return redirect("dashboard")

    return render(request, "registration/login.html", {"form": form})

def login_2fa(request):
    user_id = request.session.get("2fa_user_id")
    if not user_id:
        return redirect("login")

    user = User.objects.get(id=user_id)
    profile = UserProfile.objects.get(user=user)

    if request.method == "POST":
        code = request.POST.get("code", "").strip()
        if verify_user_otp(user, code):
            # Код правильний → логін
            auth_login(request, user)
            # Видаляємо ключ із сесії тільки після успішного входу
            if "2fa_user_id" in request.session:
                del request.session["2fa_user_id"]
            return redirect("dashboard")

        messages.error(request, "❌ Невірний код 2FA")
        # ключ залишаємо у сесії для повторної спроби

    return render(request, "login_2fa.html")