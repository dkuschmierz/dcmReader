import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

testdir = os.path.dirname(__file__)
srcdir = "../src"
sys.path.insert(0, os.path.abspath(os.path.join(testdir, srcdir)))

from dcmReader.dcm_reader import (
    DcmCharacteristicLine,
    DcmCharacteristicMap,
    DcmReader,
    DcmParameter,
    DcmParameterBlock,
)
from dcmReader.dcm_entry import DcmEntry


def read_sample_round_trip():
    original = DcmReader()
    original.read(os.path.join(testdir, "Sample.dcm"))
    written = DcmReader()
    with tempfile.TemporaryDirectory(prefix="dcm_reader_test_") as tmp_dir:
        filename = os.path.join(tmp_dir, "Sample_written")
        original.write(filename)
        written.read(filename + ".dcm")
    return original, written


class TestWriteFile(unittest.TestCase):
    def test_fileWriting(self):
        _, written = read_sample_round_trip()
        self.assertEqual(9, len(written.get_functions()))

    def test_write_retaining_original_order(self):
        dcm = DcmReader()
        dcm.read(os.path.join(testdir, "Sample.dcm"))
        with tempfile.TemporaryDirectory(prefix="dcm_reader_test_") as tmp_dir:
            dcm_file = os.path.join(tmp_dir, "sample_written.dcm")
            dcm.write(dcm_file, sort_entries=False)

            # Read the written file to check if the order is retained
            dcm_written = DcmReader()
            dcm_written.read(dcm_file)

        # Check if the number of functions is the same
        assert len(dcm.get_functions()) == len(dcm_written.get_functions())

        # Check if the order of functions is retained
        for original, written in zip(dcm.get_functions(), dcm_written.get_functions()):
            assert original.name == written.name

class TestFunctions(unittest.TestCase):
    def test_functionParsing(self):
        dcm, dcmWritten = read_sample_round_trip()
        self.assertEqual(9, len(dcm.get_functions()))
        self.assertEqual(9, len(dcmWritten.get_functions()))
        function = dcm.get_functions()[0]
        self.assertIsInstance(function, DcmEntry)
        self.assertEqual((0,), function.shape)
        self.assertEqual((), function.coords)
        self.assertEqual("1.0", function.attrs["version"])


class TestParameters(unittest.TestCase):
    def test_foundParameter(self):
        dcm, dcmWritten = read_sample_round_trip()
        self.assertEqual(2, len(dcm.get_parameters()))
        self.assertEqual(2, len(dcmWritten.get_parameters()))

    def test_valueParameter(self):
        dcm, _ = read_sample_round_trip()
        valueParameter = dcm.get_parameters()[0]

        self.assertEqual("valueParameter", valueParameter.name)
        self.assertEqual("Sample value parameter", valueParameter.description)
        self.assertEqual("ParameterFunction", valueParameter.function)
        self.assertEqual("°C", valueParameter.unit)
        self.assertEqual(25.0, valueParameter.value)
        self.assertEqual((), valueParameter.shape)
        self.assertEqual(25.0, valueParameter.values.item())
        self.assertEqual(27.5, valueParameter.variants["VariantA"])
        self.assertEqual(None, valueParameter.text)
        self.assertEqual("Sample comment\nSecond comment line\n", valueParameter.comment)

    def test_textParameter(self):
        dcm, _ = read_sample_round_trip()
        valueParameter = dcm.get_parameters()[1]

        self.assertEqual("textParameter", valueParameter.name)
        self.assertEqual("Sample text parameter", valueParameter.description)
        self.assertEqual("ParameterFunction", valueParameter.function)
        self.assertEqual("-", valueParameter.unit)
        self.assertEqual(None, valueParameter.value)
        self.assertEqual("ParameterB", valueParameter.variants["VariantA"])
        self.assertEqual("ParameterA", valueParameter.text)
        self.assertEqual((), valueParameter.shape)
        self.assertEqual("ParameterA", valueParameter.values.item())

    def test_ordering_parameter_with_only_name(self):
        p1 = DcmParameter("p1")
        p2 = DcmParameter("p2")
        assert p1 < p2, 'Expecting lexicographic ordering based on names'

class TestParameterBlock(unittest.TestCase):
    def test_blockParameter_text_round_trip(self):
        cases = [
            ("32", "  TEXT" + '   "false"' * 32, ["false"] * 32),
            ("3", '  TEXT "two words" ""\n  TEXT\t"001"', ["two words", "", "001"]),
            ("1", r'  TEXT "say \"hello\""', [r'say \"hello\"']),
            ("2 @ 2", '  TEXT "true" "false"\n  TEXT "false" "true"', [["true", "false"], ["false", "true"]]),
        ]
        with tempfile.TemporaryDirectory(prefix="dcm_reader_test_") as tmp_dir:
            dcm_file = os.path.join(tmp_dir, "text.dcm")
            for dimensions, rows, expected in cases:
                with self.subTest(dimensions=dimensions):
                    with open(dcm_file, "w", encoding="utf-8") as source:
                        source.write(
                            "KONSERVIERUNG_FORMAT 2.0\n"
                            f"FESTWERTEBLOCK Var_Name {dimensions}\n"
                            '  EINHEIT_W ""\n'
                            f"{rows}\nEND\n"
                        )

                    dcm = DcmReader()
                    written = DcmReader()
                    with patch("dcmReader.dcm_reader.logger") as logger:
                        dcm.read(dcm_file)
                        np.testing.assert_array_equal(dcm.get_block_parameters()[0].values, expected)
                        dcm.write(dcm_file)
                        written.read(dcm_file)

                    logger.warning.assert_not_called()
                    logger.error.assert_not_called()
                    block = written.get_block_parameters()[0]
                    np.testing.assert_array_equal(block.values, expected)
                    self.assertEqual("", block.unit)

    def test_blockParameter_unterminated_text(self):
        with self.assertRaises(ValueError):
            DcmReader().parse_block_parameters('TEXT "true" "false')

    def test_blockParameter1D_continued_values(self):
        with tempfile.TemporaryDirectory(prefix="dcm_reader_test_") as tmp_dir:
            dcm_file = os.path.join(tmp_dir, "continued.dcm")
            with open(dcm_file, "w", encoding="utf-8") as source:
                source.write(
                    "KONSERVIERUNG_FORMAT 2.0\n"
                    "FESTWERTEBLOCK continued 5\n"
                    "  WERT 1 2\n"
                    "  WERT 3\n"
                    "  WERT 4 5\n"
                    "END\n"
                )

            dcm = DcmReader()
            with patch("dcmReader.dcm_reader.logger") as logger:
                dcm.read(dcm_file)
                dcm.write(dcm_file)
                written = DcmReader()
                written.read(dcm_file)

            logger.error.assert_not_called()
            block = dcm.get_block_parameters()[0]
            self.assertEqual(5, block.x_dimension)
            self.assertEqual(1, block.y_dimension)
            np.testing.assert_array_equal(block.values, [1, 2, 3, 4, 5])
            np.testing.assert_array_equal(block.values, written.get_block_parameters()[0].values)

    def test_blockParameter_dimensions(self):
        cases = [
            ("single_line", "4", "  WERT 1 2 3 4\n", []),
            ("explicit_single_row", "4 @ 1", "  WERT 1\n  WERT 2 3 4\n", []),
            ("short", "4", "  WERT 1\n  WERT 2 3\n", ["X"]),
            ("excess", "4", "  WERT 1 2 3 4\n  WERT 5\n", ["X"]),
            ("missing", "4", "", ["X"]),
            ("matrix", "2 @ 2", "  WERT 1 2\n  WERT 3 4\n", []),
            ("matrix_width", "2 @ 2", "  WERT 1\n  WERT 2 3 4\n", ["X", "X"]),
            ("matrix_rows", "2 @ 2", "  WERT 1 2\n", ["Y"]),
            ("short_text", "3", '  TEXT "true" "false"\n', ["X"]),
            ("text_matrix", "2 @ 2", '  TEXT "true"\n', ["X", "Y"]),
        ]
        with tempfile.TemporaryDirectory(prefix="dcm_reader_test_") as tmp_dir:
            dcm_file = os.path.join(tmp_dir, "dimensions.dcm")
            for name, dimensions, values, errors in cases:
                with self.subTest(name=name):
                    with open(dcm_file, "w", encoding="utf-8") as source:
                        source.write(
                            "KONSERVIERUNG_FORMAT 2.0\n"
                            f"FESTWERTEBLOCK {name} {dimensions}\n"
                            f"{values}END\n"
                        )

                    dcm = DcmReader()
                    with patch("dcmReader.dcm_reader.logger") as logger:
                        dcm.read(dcm_file)

                    self.assertEqual(
                        [(f"{axis} dimension in %s do not match description!", name) for axis in errors],
                        [entry.args for entry in logger.error.call_args_list],
                    )
                    self.assertEqual(1, len(dcm.get_block_parameters()))

    def test_blockParameter1D(self):
        dcm, dcmWritten = read_sample_round_trip()
        blockParameter = dcm.get_block_parameters()[0]
        blockParameterWritten = dcmWritten.get_block_parameters()[0]

        self.assertEqual("blockParameter1D", blockParameter.name)
        self.assertEqual("Sample block parameters", blockParameter.description)
        self.assertEqual("BlockParameterFunction", blockParameter.function)
        self.assertEqual("BlockParameterDisplayname", blockParameter.display_name)
        self.assertEqual("°C", blockParameter.unit)
        np.testing.assert_array_equal(blockParameter.values, [0.75, -0.25, 0.5, 1.5])
        self.assertEqual("Sample comment\n", blockParameter.comment)

        self.assertEqual("blockParameter1D", blockParameterWritten.name)
        self.assertEqual("Sample block parameters", blockParameterWritten.description)
        self.assertEqual("BlockParameterFunction", blockParameterWritten.function)
        self.assertEqual("BlockParameterDisplayname", blockParameterWritten.display_name)
        self.assertEqual("°C", blockParameterWritten.unit)
        np.testing.assert_array_equal(blockParameterWritten.values, blockParameter.values)
        self.assertEqual("Sample comment\n", blockParameterWritten.comment)

    def test_blockParameter2D(self):
        dcm, dcmWritten = read_sample_round_trip()
        blockParameter = dcm.get_block_parameters()[1]
        blockParameterWritten = dcmWritten.get_block_parameters()[1]

        self.assertEqual("blockParameter2D", blockParameter.name)
        self.assertEqual("Sample block parameters", blockParameter.description)
        self.assertEqual("BlockParameterFunction", blockParameter.function)
        self.assertEqual("BlockParameterDisplayname", blockParameter.display_name)
        self.assertEqual("°C", blockParameter.unit)
        self.assertEqual(0.75, blockParameter.values[0][0])
        self.assertEqual(-0.25, blockParameter.values[0][1])
        self.assertEqual(0.5, blockParameter.values[0][2])
        self.assertEqual(1.5, blockParameter.values[0][3])
        self.assertEqual(10.75, blockParameter.values[1][0])
        self.assertEqual(-10.25, blockParameter.values[1][1])
        self.assertEqual(10.5, blockParameter.values[1][2])
        self.assertEqual(11.5, blockParameter.values[1][3])

        self.assertEqual("blockParameter2D", blockParameterWritten.name)
        self.assertEqual("Sample block parameters", blockParameterWritten.description)
        self.assertEqual("BlockParameterFunction", blockParameterWritten.function)
        self.assertEqual("BlockParameterDisplayname", blockParameterWritten.display_name)
        self.assertEqual("°C", blockParameterWritten.unit)
        self.assertEqual(0.75, blockParameterWritten.values[0][0])
        self.assertEqual(-0.25, blockParameterWritten.values[0][1])
        self.assertEqual(0.5, blockParameterWritten.values[0][2])
        self.assertEqual(1.5, blockParameterWritten.values[0][3])
        self.assertEqual(10.75, blockParameterWritten.values[1][0])
        self.assertEqual(-10.25, blockParameterWritten.values[1][1])
        self.assertEqual(10.5, blockParameterWritten.values[1][2])
        self.assertEqual(11.5, blockParameterWritten.values[1][3])

    def test_ordering_parameter_block_with_only_name(self):
        p1 = DcmParameterBlock("p1")
        p2 = DcmParameterBlock("p2")
        assert p1 < p2, 'Expecting lexicographic ordering based on names'

class TestCharacteristicLines(unittest.TestCase):
    def test_characteristicLine(self):
        dcm, dcmWritten = read_sample_round_trip()
        characteristic = dcm.get_characteristic_lines()[0]
        characteristicWritten = dcmWritten.get_characteristic_lines()[0]

        self.assertEqual(1, len(dcm.get_characteristic_lines()))

        self.assertEqual("characteristicLine", characteristic.name)
        self.assertEqual("Sample characteristic line", characteristic.description)
        self.assertEqual("CharacteristicLineFunction", characteristic.function)
        self.assertEqual("CharacteristicLineDisplayname", characteristic.display_name)
        self.assertEqual("°", characteristic.unit_values)
        self.assertEqual("s", characteristic.unit_x)
        np.testing.assert_array_equal(characteristic.coords[0], np.arange(8))
        np.testing.assert_array_equal(characteristic.values, [0, 80, 120, 180, 220, 260, 300, 340])
        self.assertEqual("DISTRIBUTION X", characteristic.x_mapping)
        self.assertEqual("Sample comment\n", characteristic.comment)

        self.assertEqual(1, len(dcmWritten.get_characteristic_lines()))

        self.assertEqual("characteristicLine", characteristicWritten.name)
        self.assertEqual("Sample characteristic line", characteristicWritten.description)
        self.assertEqual("CharacteristicLineFunction", characteristicWritten.function)
        self.assertEqual("CharacteristicLineDisplayname", characteristicWritten.display_name)
        self.assertEqual("°", characteristicWritten.unit_values)
        self.assertEqual("s", characteristicWritten.unit_x)
        np.testing.assert_array_equal(characteristicWritten.coords[0], characteristic.coords[0])
        np.testing.assert_array_equal(characteristicWritten.values, characteristic.values)
        self.assertEqual("DISTRIBUTION X", characteristicWritten.x_mapping)
        self.assertEqual("Sample comment\n", characteristicWritten.comment)

    def test_fixedCharacteristicLine(self):
        dcm, dcmWritten = read_sample_round_trip()
        characteristic = dcm.get_fixed_characteristic_lines()[0]
        characteristicWritten = dcmWritten.get_fixed_characteristic_lines()[0]

        self.assertEqual(1, len(dcm.get_fixed_characteristic_lines()))

        self.assertEqual("fixedCharacteristicLine", characteristic.name)
        self.assertEqual("Sample fixed characteristic line", characteristic.description)
        self.assertEqual("FixedCharacteristicLineFunction", characteristic.function)
        self.assertEqual(
            "FixedCharacteristicLineDisplayname", characteristic.display_name
        )
        self.assertEqual("°", characteristic.unit_values)
        self.assertEqual("s", characteristic.unit_x)
        np.testing.assert_array_equal(characteristic.coords[0], np.arange(6))
        np.testing.assert_array_equal(characteristic.values, [45, 90, 135, 180, 225, 270])
        self.assertEqual("DISTRIBUTION X", characteristic.x_mapping)
        self.assertEqual("Sample comment\n", characteristic.comment)

        self.assertEqual(1, len(dcmWritten.get_fixed_characteristic_lines()))

        self.assertEqual("fixedCharacteristicLine", characteristicWritten.name)
        self.assertEqual("Sample fixed characteristic line", characteristicWritten.description)
        self.assertEqual("FixedCharacteristicLineFunction", characteristicWritten.function)
        self.assertEqual(
            "FixedCharacteristicLineDisplayname", characteristicWritten.display_name
        )
        self.assertEqual("°", characteristicWritten.unit_values)
        self.assertEqual("s", characteristicWritten.unit_x)
        np.testing.assert_array_equal(characteristicWritten.coords[0], characteristic.coords[0])
        np.testing.assert_array_equal(characteristicWritten.values, characteristic.values)
        self.assertEqual("DISTRIBUTION X", characteristicWritten.x_mapping)
        self.assertEqual("Sample comment\n", characteristicWritten.comment)

    def test_groupCharacteristicLine(self):
        dcm, dcmWritten = read_sample_round_trip()
        characteristic = dcm.get_group_characteristic_lines()[0]
        characteristicWritten = dcmWritten.get_group_characteristic_lines()[0]

        self.assertEqual(1, len(dcm.get_group_characteristic_lines()))

        self.assertEqual("groupCharacteristicLine", characteristic.name)
        self.assertEqual("Sample group characteristic line", characteristic.description)
        self.assertEqual("GroupCharacteristicLineFunction", characteristic.function)
        self.assertEqual(
            "GroupCharacteristicLineDisplayname", characteristic.display_name
        )
        self.assertEqual("°", characteristic.unit_values)
        self.assertEqual("s", characteristic.unit_x)
        np.testing.assert_array_equal(characteristic.coords[0], [1, 2, 3])
        np.testing.assert_array_equal(characteristic.values, [-45, -90, -135])
        self.assertEqual("DISTRIBUTION X", characteristic.x_mapping)
        self.assertEqual("Sample comment\n", characteristic.comment)

        self.assertEqual(1, len(dcmWritten.get_group_characteristic_lines()))

        self.assertEqual("groupCharacteristicLine", characteristicWritten.name)
        self.assertEqual("Sample group characteristic line", characteristicWritten.description)
        self.assertEqual("GroupCharacteristicLineFunction", characteristicWritten.function)
        self.assertEqual(
            "GroupCharacteristicLineDisplayname", characteristicWritten.display_name
        )
        self.assertEqual("°", characteristicWritten.unit_values)
        self.assertEqual("s", characteristicWritten.unit_x)
        np.testing.assert_array_equal(characteristicWritten.coords[0], characteristic.coords[0])
        np.testing.assert_array_equal(characteristicWritten.values, characteristic.values)
        self.assertEqual("DISTRIBUTION X", characteristicWritten.x_mapping)
        self.assertEqual("Sample comment\n", characteristicWritten.comment)

    def test_ordering_characteristic_line_with_only_name(self):
        cl1 = DcmCharacteristicLine("cl1")
        cl2 = DcmCharacteristicLine("cl2")
        assert cl1 < cl2, 'Expecting lexicographic ordering based on names'

class TestCharacteristicMaps(unittest.TestCase):
    def test_characteristicMap(self):
        dcm, dcmWritten = read_sample_round_trip()
        characteristic = dcm.get_characteristic_maps()[0]
        characteristicWritten = dcmWritten.get_characteristic_maps()[0]

        self.assertEqual(1, len(dcm.get_characteristic_maps()))

        self.assertEqual("characteristicMap", characteristic.name)
        self.assertEqual("Sample characteristic map", characteristic.description)
        self.assertEqual("CharacteristicMapFunction", characteristic.function)
        self.assertEqual("CharacteristicMapDisplayname", characteristic.display_name)
        self.assertEqual("bar", characteristic.unit_values)
        self.assertEqual("°C", characteristic.unit_x)
        self.assertEqual("m/s", characteristic.unit_y)
        self.assertEqual((2, 6), characteristic.shape)
        np.testing.assert_array_equal(characteristic.coords[0], [1, 2])
        np.testing.assert_array_equal(characteristic.coords[1], [1, 2, 3, 4, 5, 6])
        np.testing.assert_array_equal(characteristic.values, [[0, 0.4, 0.8, 1, 1.4, 1.8], [1, 2, 3, 2, 3, 4]])
        self.assertEqual("DISTRIBUTION X", characteristic.x_mapping)
        self.assertEqual("DISTRIBUTION Y", characteristic.y_mapping)
        self.assertEqual("Sample comment\n", characteristic.comment)

        self.assertEqual(1, len(dcmWritten.get_characteristic_maps()))

        self.assertEqual("characteristicMap", characteristicWritten.name)
        self.assertEqual("Sample characteristic map", characteristicWritten.description)
        self.assertEqual("CharacteristicMapFunction", characteristicWritten.function)
        self.assertEqual("CharacteristicMapDisplayname", characteristicWritten.display_name)
        self.assertEqual("bar", characteristicWritten.unit_values)
        self.assertEqual("°C", characteristicWritten.unit_x)
        self.assertEqual("m/s", characteristicWritten.unit_y)
        np.testing.assert_array_equal(characteristicWritten.coords[0], characteristic.coords[0])
        np.testing.assert_array_equal(characteristicWritten.coords[1], characteristic.coords[1])
        np.testing.assert_array_equal(characteristicWritten.values, characteristic.values)
        self.assertEqual("DISTRIBUTION X", characteristicWritten.x_mapping)
        self.assertEqual("DISTRIBUTION Y", characteristicWritten.y_mapping)
        self.assertEqual("Sample comment\n", characteristicWritten.comment)

    def test_fixedCharacteristicMap(self):
        dcm, dcmWritten = read_sample_round_trip()
        characteristic = dcm.get_fixed_characteristic_maps()[0]
        characteristicWritten = dcmWritten.get_fixed_characteristic_maps()[0]

        self.assertEqual(1, len(dcm.get_fixed_characteristic_maps()))

        self.assertEqual("fixedCharacteristicMap", characteristic.name)
        self.assertEqual("Sample fixed characteristic map", characteristic.description)
        self.assertEqual("FixedCharacteristicMapFunction", characteristic.function)
        self.assertEqual(
            "FixedCharacteristicMapDisplayname", characteristic.display_name
        )
        self.assertEqual("bar", characteristic.unit_values)
        self.assertEqual("°C", characteristic.unit_x)
        self.assertEqual("m/s", characteristic.unit_y)
        np.testing.assert_array_equal(characteristic.coords[0], [0, 1])
        np.testing.assert_array_equal(characteristic.coords[1], [1, 2, 3, 4, 5, 6])
        np.testing.assert_array_equal(characteristic.values, [[0, 0.4, 0.8, 1, 1.4, 1.8], [1, 2, 3, 2, 3, 4]])
        self.assertEqual("DISTRIBUTION X", characteristic.x_mapping)
        self.assertEqual("DISTRIBUTION Y", characteristic.y_mapping)
        self.assertEqual("Sample comment\n", characteristic.comment)

        self.assertEqual(1, len(dcmWritten.get_fixed_characteristic_maps()))

        self.assertEqual("fixedCharacteristicMap", characteristicWritten.name)
        self.assertEqual("Sample fixed characteristic map", characteristicWritten.description)
        self.assertEqual("FixedCharacteristicMapFunction", characteristicWritten.function)
        self.assertEqual(
            "FixedCharacteristicMapDisplayname", characteristicWritten.display_name
        )
        self.assertEqual("bar", characteristicWritten.unit_values)
        self.assertEqual("°C", characteristicWritten.unit_x)
        self.assertEqual("m/s", characteristicWritten.unit_y)
        np.testing.assert_array_equal(characteristicWritten.coords[0], characteristic.coords[0])
        np.testing.assert_array_equal(characteristicWritten.coords[1], characteristic.coords[1])
        np.testing.assert_array_equal(characteristicWritten.values, characteristic.values)
        self.assertEqual("DISTRIBUTION X", characteristicWritten.x_mapping)
        self.assertEqual("DISTRIBUTION Y", characteristicWritten.y_mapping)
        self.assertEqual("Sample comment\n", characteristicWritten.comment)

    def test_groupCharacteristicMap(self):
        dcm, dcmWritten = read_sample_round_trip()
        characteristic = dcm.get_group_characteristic_maps()[0]
        characteristicWritten = dcmWritten.get_group_characteristic_maps()[0]

        self.assertEqual(1, len(dcm.get_group_characteristic_maps()))

        self.assertEqual("groupCharacteristicMap", characteristic.name)
        self.assertEqual("Sample group characteristic map", characteristic.description)
        self.assertEqual("GroupCharacteristicMapFunction", characteristic.function)
        self.assertEqual(
            "GroupCharacteristicMapDisplayname", characteristic.display_name
        )
        self.assertEqual("bar", characteristic.unit_values)
        self.assertEqual("°C", characteristic.unit_x)
        self.assertEqual("m/s", characteristic.unit_y)
        np.testing.assert_array_equal(characteristic.coords[0], [1, 2, 3])
        np.testing.assert_array_equal(characteristic.coords[1], [1, 2, 3, 4, 5, 6])
        np.testing.assert_array_equal(
            characteristic.values, [[1, 2, 3, 2, 3, 4], [2, 4, 6, 3, 4, 5], [3, 6, 9, 7, 8, 9]]
        )
        self.assertEqual("DISTRIBUTION X", characteristic.x_mapping)
        self.assertEqual("DISTRIBUTION Y", characteristic.y_mapping)
        self.assertEqual("Sample comment\n", characteristic.comment)

        self.assertEqual(1, len(dcmWritten.get_group_characteristic_maps()))

        self.assertEqual("groupCharacteristicMap", characteristicWritten.name)
        self.assertEqual("Sample group characteristic map", characteristicWritten.description)
        self.assertEqual("GroupCharacteristicMapFunction", characteristicWritten.function)
        self.assertEqual(
            "GroupCharacteristicMapDisplayname", characteristicWritten.display_name
        )
        self.assertEqual("bar", characteristicWritten.unit_values)
        self.assertEqual("°C", characteristicWritten.unit_x)
        self.assertEqual("m/s", characteristicWritten.unit_y)
        np.testing.assert_array_equal(characteristicWritten.coords[0], characteristic.coords[0])
        np.testing.assert_array_equal(characteristicWritten.coords[1], characteristic.coords[1])
        np.testing.assert_array_equal(characteristicWritten.values, characteristic.values)
        self.assertEqual("DISTRIBUTION X", characteristicWritten.x_mapping)
        self.assertEqual("DISTRIBUTION Y", characteristicWritten.y_mapping)
        self.assertEqual("Sample comment\n", characteristicWritten.comment)

    def test_ordering_characteristic_line_with_only_name(self):
        cm1 = DcmCharacteristicMap("cm1")
        cm2 = DcmCharacteristicMap("cm2")
        assert cm1 < cm2, 'Expecting lexicographic ordering based on names'

class TestDistribution(unittest.TestCase):
    def test_distribution(self):
        dcm, dcmWritten = read_sample_round_trip()
        distribution = dcm.get_distributions()[0]
        distributionWritten = dcmWritten.get_distributions()[0]

        self.assertEqual(1, len(dcm.get_distributions()))

        self.assertEqual("distrib", distribution.name)
        self.assertEqual("Sample distribution", distribution.description)
        self.assertEqual("DistributionFunction", distribution.function)
        self.assertEqual("DistributionDisplayname", distribution.display_name)
        self.assertEqual("mm", distribution.unit_x)
        self.assertEqual((0,), distribution.shape)
        np.testing.assert_array_equal(distribution.coords[0], [1, 2, 3])
        self.assertEqual("SST\n", distribution.comment)

        self.assertEqual(1, len(dcmWritten.get_distributions()))

        self.assertEqual("distrib", distributionWritten.name)
        self.assertEqual("Sample distribution", distributionWritten.description)
        self.assertEqual("DistributionFunction", distributionWritten.function)
        self.assertEqual("DistributionDisplayname", distributionWritten.display_name)
        self.assertEqual("mm", distributionWritten.unit_x)
        self.assertEqual((0,), distributionWritten.shape)
        np.testing.assert_array_equal(distributionWritten.coords[0], distribution.coords[0])
        self.assertEqual("SST\n", distributionWritten.comment)


class TestNumpyRoundTrip(unittest.TestCase):
    def test_map_preserves_duplicate_coordinates_and_writes_array_edits(self):
        source = (
            "KONSERVIERUNG_FORMAT 2.0\n"
            "KENNFELD repeated 3 2\n"
            "  ST/X 8 6\n  ST/X 8\n"
            "  ST/Y 4\n  WERT 10 20\n  WERT 30\n"
            "  ST/Y 4\n  WERT 40 50 60\n"
            "END\n"
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "map.dcm"
            path.write_text(source, encoding="utf-8")
            original = DcmReader()
            written = DcmReader()
            with patch("dcmReader.dcm_reader.logger") as logger:
                original.read(path)
                table = original.get_characteristic_maps()[0]
                self.assertIsInstance(table, DcmEntry)
                self.assertIsInstance(table.values, np.ndarray)
                np.testing.assert_array_equal(table.values, [[10, 20, 30], [40, 50, 60]])
                table.values[1, 2] = 60 * 2
                table.attrs["unit_values"] = "bar"
                self.assertEqual("bar", table.unit_values)
                original.write(path)
                written.read(path)
            logger.error.assert_not_called()
        table = written.get_characteristic_maps()[0]
        np.testing.assert_array_equal(table.coords[0], [4, 4])
        np.testing.assert_array_equal(table.coords[1], [8, 6, 8])
        np.testing.assert_array_equal(table.values, [[10, 20, 30], [40, 50, 120]])
        self.assertEqual("bar", table.attrs["unit_values"])

    def test_ragged_rows_and_large_integers_round_trip(self):
        source = (
            "KONSERVIERUNG_FORMAT 2.0\n"
            "KENNFELD ragged 2 2\n"
            "  ST/X 1 2\n"
            "  ST/Y 1\n  WERT 9007199254740993 0.5\n"
            "  ST/Y 2\n  WERT 3\n"
            "END\n"
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ragged.dcm"
            path.write_text(source, encoding="utf-8")
            original = DcmReader()
            written = DcmReader()
            with self.assertLogs("dcmReader.dcm_reader", level="ERROR") as logged:
                original.read(path)
                original.write(path)
                written.read(path)
            self.assertEqual(2, len(logged.records))
        table = written.get_characteristic_maps()[0]
        self.assertEqual((2,), table.shape)
        self.assertEqual(9007199254740993, table.values[0][0])
        self.assertEqual(0.5, table.values[0][1])
        np.testing.assert_array_equal(table.values[1], [3])


if __name__ == "__main__":
    unittest.main()
