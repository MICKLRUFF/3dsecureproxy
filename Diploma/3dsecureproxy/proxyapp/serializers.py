from rest_framework import serializers
from .models import Command

class CommandSerializer(serializers.ModelSerializer):
    confirmed_count = serializers.IntegerField(source='confirmed_users.count', read_only=True)
    command = serializers.SerializerMethodField()

    class Meta:
        model = Command
        fields = ['id', 'command', 'status', 'confirmed_count', 'created_at']

    def get_command(self, obj):
        if obj.payload and isinstance(obj.payload, dict):
            return obj.payload.get('raw')
        if obj.payload_raw:
            return obj.payload_raw
        return None
