import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from check_net_names import check, endpoints
from groups import read


class NetNames(unittest.TestCase):
    def setUp(self):
        self.expected = read(ROOT / 'evals/drawing/usb-c-names.json')
        self.actual = {'components': {}}
        for pin, name in endpoints(self.expected).items():
            ref, number = pin.split('.')
            part = self.actual['components'].setdefault(
                ref, {'props': {'Designator': ref}, 'pinInfoMap': {}})
            part['pinInfoMap'][number] = {'net': name}

    def test_usb_input_and_unrelated_nets(self):
        nets = dict(self.expected['nets'], GND=['J1.A12'], AXP_DC1=['U1.21'])
        self.assertEqual(check(self.expected, {'nets': nets}), [])
        self.assertEqual(check(self.expected, self.actual), [])

    def test_blanket_pmic_prefix(self):
        nets = {n.replace('USB_', 'AXP_'): pins for n, pins in self.expected['nets'].items()}
        self.assertEqual(len(check(self.expected, {'nets': nets})), 9)

    def test_incomplete_rename(self):
        self.actual['components']['U1']['pinInfoMap']['37']['net'] = 'AXP_VBUS'
        issues = check(self.expected, self.actual)
        self.assertEqual(len(issues), 1)
        self.assertIn('U1.37', issues[0])

    def test_missing_pull_down_and_unintended_merge(self):
        del self.actual['components']['R12']
        self.actual['components']['J1']['pinInfoMap']['B5']['net'] = 'USB_CC1'
        self.actual['components']['J1']['pinInfoMap']['A12'] = {'net': 'USB_VBUS'}
        self.assertEqual(len(check(self.expected, self.actual)), 3)

    def test_separate_domains_and_custom_prefix(self):
        expected = {'nets': {'TYPEC_VBUS': ['J1.A9', 'U2.1'], 'TPS_OUT': ['U2.2', 'U1.37']}}
        self.assertEqual(check(expected, expected), [])
        with self.assertRaises(ValueError):
            check(expected, {'nets': dict(expected['nets'], AXP_VBUS=['U1.37'])})

    def test_private_bus(self):
        owner = read(ROOT / 'evals/drawing/module-i2c.json')
        self.assertEqual(check(owner, owner), [])
        bare = {'nets': {n[4:]: ps for n, ps in owner['nets'].items()}}
        self.assertEqual(len(check(bare, bare)), 2)
        self.assertTrue(check(owner, bare))
        self.assertTrue(check(dict(owner, nets=bare['nets']), bare))

    def test_shared_bus_requires_reason(self):
        bus = {'nets': {'I2C0_SDA': ['U1.1', 'U2.2']}}
        bus['interfaces'] = [dict(scope='shared', signals=['I2C0_SDA'])]
        with self.assertRaises(ValueError):
            check(bus, bus)
        bus['interfaces'][0]['reason'] = 'U1 与 U2 按设计共网'
        self.assertEqual(check(bus, bus), [])

    def test_generic_protocol_is_not_a_module(self):
        plan = {'nets': {'SPI_MOSI': ['U1.1']},
                'interfaces': [dict(scope='private', prefix='SPI', signals=['MOSI'])]}
        with self.assertRaises(ValueError):
            check(plan, plan)


if __name__ == "__main__":
    unittest.main()
