import struct
import unittest

from .ios_v14 import (
    BATTLE_END,
    BATTLE_RESULT,
    BATTLE_START,
    BATTLE_DATA,
    LEGACY_BOOTSTRAP_TOTAL_LENGTHS,
    decode_battle_end,
    decode_battle_start,
    decode_battle_data,
    decode_battle_result,
    validate_bootstrap_message,
)


class IOSV14StructureTests(unittest.TestCase):
    def test_known_bootstrap_total_lengths(self):
        for message_id, length in LEGACY_BOOTSTRAP_TOTAL_LENGTHS.items():
            with self.subTest(message_id=message_id):
                message = struct.pack('<H', message_id) + bytes(length - 2)
                parsed = validate_bootstrap_message(message)
                self.assertEqual(parsed.message_id, message_id)
                self.assertEqual(len(parsed.raw), length)

    def test_bootstrap_rejects_wrong_size_and_unmapped_id(self):
        with self.assertRaises(ValueError):
            validate_bootstrap_message(struct.pack('<H', 0x04) + bytes(1))
        with self.assertRaises(ValueError):
            validate_bootstrap_message(struct.pack('<H', 0x112) + bytes(2))

    def test_battle_start_requires_observed_id_and_size(self):
        packet = bytearray(struct.pack('<H', BATTLE_START) + bytes(0x1A))
        struct.pack_into('<H', packet, 2, 0x1234)
        packet[0x17:0x1A] = bytes((0xAA, 1, 1))
        parsed = decode_battle_start(packet)
        self.assertEqual(parsed.raw, packet)
        self.assertEqual(parsed.word_02, 0x1234)
        self.assertEqual((parsed.byte_17, parsed.byte_18, parsed.byte_19),
                         (0xAA, 1, 1))
        with self.assertRaises(ValueError):
            decode_battle_start(packet[:-1])

    def test_battle_data_splits_primary_and_auxiliary_records(self):
        prefix = bytearray(0x1C)
        struct.pack_into('<H', prefix, 0, BATTLE_DATA)
        prefix[0x18] = 2
        prefix[0x1A] = 1
        primary = bytes(range(0x30))
        auxiliary = bytes(range(0x0C))
        packet = bytes(prefix) + primary + auxiliary

        parsed = decode_battle_data(packet)
        self.assertEqual(parsed.primary_count, 2)
        self.assertEqual(parsed.auxiliary_count, 1)
        self.assertEqual(parsed.primary_records, (primary[:0x18], primary[0x18:]))
        self.assertEqual(parsed.auxiliary_records, (auxiliary,))

    def test_battle_data_rejects_wrong_length_and_excess_primary_count(self):
        packet = bytearray(0x1C)
        struct.pack_into('<H', packet, 0, BATTLE_DATA)
        packet[0x18] = 1
        with self.assertRaises(ValueError):
            decode_battle_data(packet)

        packet = bytearray(0x1C)
        struct.pack_into('<H', packet, 0, BATTLE_DATA)
        packet[0x18] = 6
        with self.assertRaises(ValueError):
            decode_battle_data(packet)

    def test_battle_result_checks_three_dynamic_tail_counts(self):
        prefix = bytearray(0x78)
        struct.pack_into('<H', prefix, 0, BATTLE_RESULT)
        prefix[0x21] = 2
        prefix[0x22] = 1
        prefix[0x23] = 3
        tail = bytes(range(4 * 2 + 4 * 1 + 8 * 3))
        packet = bytes(prefix) + tail

        parsed = decode_battle_result(packet)
        self.assertEqual((parsed.count_21, parsed.count_22, parsed.count_23),
                         (2, 1, 3))
        self.assertEqual(parsed.prefix, bytes(prefix))
        self.assertEqual(parsed.list_21_records, (tail[:4], tail[4:8]))
        self.assertEqual(parsed.list_22_records, (tail[8:12],))
        self.assertEqual(parsed.list_23_records, (tail[12:20], tail[20:28], tail[28:36]))

    def test_battle_result_rejects_inconsistent_dynamic_length(self):
        packet = bytearray(0x78)
        struct.pack_into('<H', packet, 0, BATTLE_RESULT)
        packet[0x21] = 1
        with self.assertRaises(ValueError):
            decode_battle_result(packet)

        packet = bytearray(0x78)
        struct.pack_into('<H', packet, 0, BATTLE_RESULT)
        packet[0x22] = 3
        with self.assertRaises(ValueError):
            decode_battle_result(packet)

    def test_battle_end_splits_opaque_area_and_six_byte_records(self):
        event_area = bytes(range(0x20))
        events = bytes(range(12))
        prefix = bytearray(0x14)
        struct.pack_into('<H', prefix, 0, BATTLE_END)
        prefix[2] = 0xFF
        prefix[3] = 2
        prefix[4] = len(event_area)
        packet = bytes(prefix) + event_area + events

        parsed = decode_battle_end(packet)
        self.assertEqual(parsed.result_byte, 0xFF)
        self.assertEqual(parsed.event_count, 2)
        self.assertEqual(parsed.event_area, event_area)
        self.assertEqual(parsed.event_records, (events[:6], events[6:]))

    def test_battle_end_rejects_inconsistent_counts(self):
        packet = bytearray(0x14)
        struct.pack_into('<H', packet, 0, BATTLE_END)
        packet[3] = 1
        packet[4] = 0
        with self.assertRaises(ValueError):
            decode_battle_end(packet)


if __name__ == '__main__':
    unittest.main()
