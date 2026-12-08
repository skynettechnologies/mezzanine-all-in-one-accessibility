from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('accessibility', '0002_alter_allinoneaccessibility_aioa_icon_size_and_more'),
    ]

    operations = [
        migrations.AlterModelOptions(
            name='allinoneaccessibility',
            options={'verbose_name': 'All In One Accessibility', 'verbose_name_plural': 'All In One Accessibility'},
        ),
    ]
