from django.db.models.signals import post_delete, pre_save
from django.dispatch import receiver
from .models import Claim


@receiver(post_delete, sender=Claim)
def delete_proof_image(sender, instance, **kwargs):
    if instance.proof_image:
        instance.proof_image.delete(save=False)


@receiver(pre_save, sender=Claim)
def replace_proof_image(sender, instance, **kwargs):
    if instance.pk:
        old = Claim.objects.filter(pk=instance.pk).first()
        if old and old.proof_image and old.proof_image != instance.proof_image:
            old.proof_image.delete(save=False)
