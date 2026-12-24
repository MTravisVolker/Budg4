from rest_framework import serializers
from .models import Status, Recurrence, Category, BankAccount, BankAccountInstance, Bill, DueBill, AuditLog


def _request_user(serializer):
    request = serializer.context.get('request')
    user = getattr(request, 'user', None)
    if user is None or not getattr(user, 'is_authenticated', False):
        return None
    return user


def _reject_hidden(user, value, label):
    """Reject a related row that belongs to someone else.

    A null owner means a shared catalog entry, which every signed-in user may use.
    """
    if value is None:
        return
    if user is None or getattr(value, 'user_id', None) not in (None, user.id):
        raise serializers.ValidationError(f'That {label} is not yours.')


class CatalogSerializer(serializers.ModelSerializer):
    editable = serializers.SerializerMethodField()

    def get_editable(self, obj):
        user = _request_user(self)
        if user is None:
            return False
        if user.is_staff:
            return True
        return obj.user_id == user.id


class StatusSerializer(CatalogSerializer):
    class Meta:
        model = Status
        fields = '__all__'
        read_only_fields = ['user']


class RecurrenceSerializer(CatalogSerializer):
    class Meta:
        model = Recurrence
        fields = '__all__'
        read_only_fields = ['user']


class CategorySerializer(CatalogSerializer):
    class Meta:
        model = Category
        fields = '__all__'
        read_only_fields = ['user']


class BankAccountSerializer(serializers.ModelSerializer):
    class Meta:
        model = BankAccount
        fields = '__all__'
        read_only_fields = ['user']


class BankAccountInstanceSerializer(serializers.ModelSerializer):
    class Meta:
        model = BankAccountInstance
        fields = '__all__'

    def validate(self, attrs):
        user = _request_user(self)
        if 'bank_account' in attrs:
            _reject_hidden(user, attrs.get('bank_account'), 'account')
        if 'status' in attrs:
            _reject_hidden(user, attrs.get('status'), 'status')
        return attrs


class BillSerializer(serializers.ModelSerializer):
    class Meta:
        model = Bill
        fields = '__all__'
        read_only_fields = ['user']

    def validate(self, attrs):
        user = _request_user(self)
        if 'draft_account' in attrs:
            _reject_hidden(user, attrs.get('draft_account'), 'account')
        if 'category' in attrs:
            _reject_hidden(user, attrs.get('category'), 'category')
        if 'recurrence' in attrs:
            _reject_hidden(user, attrs.get('recurrence'), 'recurrence')
        return attrs


class DueBillSerializer(serializers.ModelSerializer):
    class Meta:
        model = DueBill
        fields = '__all__'

    def validate(self, attrs):
        user = _request_user(self)
        if 'bill' in attrs:
            _reject_hidden(user, attrs.get('bill'), 'bill')
        if 'draft_account' in attrs:
            _reject_hidden(user, attrs.get('draft_account'), 'account')
        if 'status' in attrs:
            _reject_hidden(user, attrs.get('status'), 'status')
        if 'recurrence' in attrs:
            _reject_hidden(user, attrs.get('recurrence'), 'recurrence')
        return attrs


class AuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog
        fields = '__all__'
