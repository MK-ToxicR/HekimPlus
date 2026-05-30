"""Patient approval OR-merge contract tests (P0 #4).

`upsert_patient_rows` davranış sözleşmesi: gelen satır onayı (`approved`)
veya DB'deki mevcut onay yeterli — bir kez `True` olan onay sonraki sync'lerle
`False`'a düşmez. (Açık unapprove için ayrı bir akış var:
`approve_patient_account(..., approved=False)`.)

Not: Önceki kod review'unda bu satırda "operator precedence bug" iddiası
vardı; Python'da `A or B if C else D` zaten `(A or B) if C else D` parse
edildiği için davranış doğru. Yine de açık parantezle yazıldı ve bu
testler sözleşmeyi kilitler — gelecekteki bir refactor davranışı
değiştirirse test kırılır.
"""
from __future__ import annotations

from django.test import TestCase, override_settings

from backend_data.models import Patient
from clinicui.backend_core.storage import upsert_patient_rows


TEST_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']


@override_settings(PASSWORD_HASHERS=TEST_HASHERS)
class UpsertPatientApprovalMergeTests(TestCase):
    def _row(self, **overrides):
        base = {
            'username': 'merge_pat',
            'full_name': 'Merge Patient',
            'doctor_name': 'Dr Merge',
            'password': 'Pass12345!',
            'approved': False,
        }
        base.update(overrides)
        return base

    def test_new_patient_with_approved_false_is_false(self):
        upsert_patient_rows([self._row(approved=False)])
        patient = Patient.objects.get(username='merge_pat')
        self.assertFalse(patient.approved)

    def test_new_patient_with_approved_true_is_true(self):
        upsert_patient_rows([self._row(approved=True)])
        patient = Patient.objects.get(username='merge_pat')
        self.assertTrue(patient.approved)

    def test_existing_approved_true_stays_true_when_sync_sends_false(self):
        """KRİTİK: bir kez True olan onay, sync (approved=False) ile bozulmaz."""
        upsert_patient_rows([self._row(approved=True)])
        self.assertTrue(Patient.objects.get(username='merge_pat').approved)
        upsert_patient_rows([self._row(approved=False)])
        self.assertTrue(
            Patient.objects.get(username='merge_pat').approved,
            'Approved=True in DB must survive a later sync that sends approved=False',
        )

    def test_existing_approved_false_flips_to_true_when_sync_sends_true(self):
        upsert_patient_rows([self._row(approved=False)])
        self.assertFalse(Patient.objects.get(username='merge_pat').approved)
        upsert_patient_rows([self._row(approved=True)])
        self.assertTrue(Patient.objects.get(username='merge_pat').approved)

    def test_existing_approved_false_stays_false_when_sync_sends_false(self):
        upsert_patient_rows([self._row(approved=False)])
        upsert_patient_rows([self._row(approved=False)])
        self.assertFalse(Patient.objects.get(username='merge_pat').approved)

    def test_existing_approved_true_stays_true_when_sync_sends_true(self):
        upsert_patient_rows([self._row(approved=True)])
        upsert_patient_rows([self._row(approved=True)])
        self.assertTrue(Patient.objects.get(username='merge_pat').approved)
