from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from rest_framework_simplejwt.serializers import TokenObtainSerializer, TokenObtainPairSerializer, TokenRefreshSerializer
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.settings import api_settings
from .device_sessions import current_session, issue_token_pair
from rest_framework.exceptions import AuthenticationFailed
from rest_framework import status
from rest_framework.response import Response
from .throttles import AuthenticationThrottle


# شمارهٔ نشست دستگاه را به توکن‌های ورود کاربر فعال پیوند می‌دهد.
class ActiveUserTokenObtainPairSerializer(TokenObtainPairSerializer):
    # اطلاعات ورود را بررسی می‌کند و برای کاربر فعال توکن دسترسی و تمدید می‌سازد.
    def validate(self, attrs):
        TokenObtainSerializer.validate(self, attrs)
        user = self.user
        if not user.is_active:
            raise AuthenticationFailed("inactive_account")
        return issue_token_pair(self.context['request'], user)


# درخواست ورود را به اعتبارسنج حساب و صادرکنندهٔ توکن می‌سپارد.
class ActiveUserTokenObtainPairView(TokenObtainPairView):
    serializer_class = ActiveUserTokenObtainPairSerializer
    throttle_classes = [AuthenticationThrottle]

    # در صورت رد شدن ورود، پاسخ ۴۰۱ برمی‌گرداند تا کلاینت خطا را نمایش دهد.
    def post(self, request, *args, **kwargs):
        try:
            return super().post(request, *args, **kwargs)
        except Exception as e:
            # ???? ????? ??? ???? ?? ?? ????? ???? ??????? ? ??????? ???? ??????? ????????? ??????.
            return Response({"detail": "Account inactive or credentials invalid."}, status=status.HTTP_401_UNAUTHORIZED)


# اعتبار نشست دستگاه را پیش از تمدید توکن بررسی می‌کند.
class DeviceTokenRefreshSerializer(TokenRefreshSerializer):
    # شناسهٔ کاربر و نشست را از توکن تمدید می‌خواند. نشست منقضی یا لغوشده اجازهٔ تمدید ندارد.
    def validate(self, attrs):
        refresh = self.token_class(attrs["refresh"])
        if not current_session(refresh.get(api_settings.USER_ID_CLAIM), refresh.get("sid"), "jwt"):
            raise InvalidToken("Device session expired or revoked.")
        return super().validate(attrs)


# مسیر تمدید توکن را به اعتبارسنج نشست دستگاه وصل می‌کند.
class DeviceTokenRefreshView(TokenRefreshView):
    serializer_class = DeviceTokenRefreshSerializer
