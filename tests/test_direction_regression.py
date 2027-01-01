"""Synthetic rows based on metadata-only comparison with FRITZ!Box 6850 LTE."""
import unittest
from custom_components.vz_fritz_sms.router import RouterError, journal_fields
from custom_components.vz_fritz_sms.config_flow import format_journal

class DirectionRegressions(unittest.TestCase):
    def row(self, status, **fields):
        return {'uid':1,'date':'2026-01-01T10:00:00+01:00','text':'Synthetic example','status':status,**fields}

    def test_verified_firmware_directions(self):
        messages=journal_fields([self.row(6,sender='SYNTHETIC IN'),self.row(0,receiver='SYNTHETIC OUT')])
        self.assertEqual([x['direction'] for x in messages],['incoming','outgoing'])
        rendered=format_journal(messages,'it')
        self.assertIn('Da: SYNTHETIC IN',rendered)
        self.assertIn('A: SYNTHETIC OUT',rendered)
        self.assertIn('Ricevuto',rendered)
        self.assertIn('Inviato',rendered)

    def test_unverified_status_and_shape_remain_unknown(self):
        rows=[self.row(2,sender='SYNTHETIC IN'),self.row(0,sender='SYNTHETIC'),self.row(6,receiver='SYNTHETIC'),self.row(True,sender='SYNTHETIC'),{'status':6,'sender':'SYNTHETIC','text':'x'},self.row(6,sender='SYNTHETIC',receiver='OTHER')]
        self.assertEqual([x['direction'] for x in journal_fields(rows)],['unknown']*len(rows))

    def test_contradiction_and_invalid_receiver_fail_closed(self):
        for row in (self.row(6,sender='SYNTHETIC',direction='outgoing'),self.row(0,receiver='SYNTHETIC',incoming=True),self.row(0,receiver=12)):
            with self.assertRaises(RouterError):journal_fields([row])

    def test_false_flags_and_conflicting_aliases_are_rejected(self):
        for row in (self.row(6,sender=False,**{'from':'OTHER'}),self.row(6,sender='SYNTHETIC',incoming=False),self.row(0,receiver='SYNTHETIC',outgoing=False),self.row(0,receiver='SYNTHETIC',recipient='OTHER'),self.row(6,sender='SYNTHETIC',**{'from':'OTHER'})):
            with self.assertRaises(RouterError):journal_fields([row])

    def test_numeric_status_alias_alone_does_not_authorize_mutation(self):
        alias = self.row(6, **{'from': '+39000000001'})
        message, = journal_fields([alias], full_snapshot=True)
        self.assertEqual(message['direction'], 'unknown')
        self.assertNotIn('sender', message)
        explicit, = journal_fields([dict(alias, direction='incoming')])
        self.assertEqual((explicit['direction'], explicit['sender']), ('incoming', '+39000000001'))
