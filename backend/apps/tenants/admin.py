from django import forms
from django.contrib import admin
from django.contrib.auth.models import User
from apps.tenants.models import Store
from apps.accounts.models import StaffMember


class StoreAdminForm(forms.ModelForm):
    owner_name = forms.CharField(required=False, help_text="Fill to auto-create Store Owner on save")
    owner_phone = forms.CharField(required=False)
    owner_pin = forms.CharField(
        required=False,
        max_length=6,
        help_text="4-digit PIN for Store Owner (Staff Code will be 'OWNER')",
    )

    class Meta:
        model = Store
        fields = "__all__"


@admin.register(Store)
class StoreAdmin(admin.ModelAdmin):
    form = StoreAdminForm
    list_display = ("name", "store_code", "phone", "is_active", "max_billers", "max_packers", "max_riders", "created_at")
    search_fields = ("name", "store_code", "phone")
    list_filter = ("is_active",)

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        owner_name = form.cleaned_data.get("owner_name")
        owner_pin = form.cleaned_data.get("owner_pin")
        if owner_name and owner_pin:
            username = f"{obj.store_code}__OWNER"
            user, created = User.objects.get_or_create(username=username)
            if created:
                user.set_unusable_password()
                user.save()
            staff, _ = StaffMember.objects.get_or_create(
                store=obj,
                staff_code="OWNER",
                defaults={
                    "user": user,
                    "name": owner_name,
                    "phone": form.cleaned_data.get("owner_phone", ""),
                    "role": StaffMember.Role.OWNER,
                },
            )
            staff.name = owner_name
            staff.set_pin(owner_pin)
            staff.save()