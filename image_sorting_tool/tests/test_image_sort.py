"""Unit tests for the image_sort module."""

import os
import shutil
from collections.abc import Generator
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from image_sorting_tool.image_sort import JPEG_EXTENSIONS, File, ImageSort

tests_path = os.path.dirname(os.path.abspath(__file__))

MIXED_ASSETS_PATH = tests_path + "/../../assets/test_assets/mix"
MIXED_TEST_ASSETS = [os.path.join(MIXED_ASSETS_PATH, asset) for asset in os.listdir(MIXED_ASSETS_PATH)]
BURST_ASSETS_PATH = tests_path + "/../../assets/test_assets/burst"
BURST_TEST_ASSETS = [os.path.join(BURST_ASSETS_PATH, asset) for asset in os.listdir(BURST_ASSETS_PATH)]


@pytest.fixture(name="test_setup")
def fixture_setup_tmp_dirs_and_sorter(tmp_path) -> Generator[tuple[str, str, ImageSort], None, None]:
    """Creates a tmp directory and a sorter initialized with these directories.

    It then cleans up sorter after test completes.
    """
    # Create tmp directories for the test
    tmp_src = os.path.abspath(os.path.join(tmp_path, "src/"))
    tmp_dst = os.path.abspath(os.path.join(tmp_path, "dst/"))
    os.mkdir(tmp_src)
    os.mkdir(tmp_dst)

    mock_tk_text = MagicMock()
    sorter = ImageSort(tmp_src, tmp_dst, mock_tk_text)

    # Run test
    yield tmp_src, tmp_dst, sorter

    # Cleanup child threads
    sorter.cleanup()


def test_file_repr() -> None:
    """Test the string representation of the File object."""
    file_obj = File("dummy/path/file.jpg")
    assert repr(file_obj).startswith("File(")


def test_get_datetime_exception() -> None:
    """Test exception handling when extracting datetime fails entirely."""
    file_obj = File("bad_file_no_year_or_exif.jpg")
    result = ImageSort.get_datetime(file_obj)
    assert result.datetime is None


@pytest.mark.parametrize(
    "test_extensions,expected_sort",
    [
        (
            JPEG_EXTENSIONS,
            [
                "failed_to_sort/no_exif.jpg",
                "2000/01/20000101_010101.jpg",
                "2013/04/20130407_132135.JPG",
                "2013/04/20130408_131738.JPG",
            ],
        ),
        ([".png"], ["2017/05/20170512_184655.png"]),
        ([".mp4"], ["2018/09/20180930_165600.mp4"]),
        ([".gif"], ["2018/03/20180305_093556.gif"]),
        (
            JPEG_EXTENSIONS + [".png", ".mp4", ".gif"],
            [
                "failed_to_sort/no_exif.jpg",
                "2013/04/20130407_132135.JPG",
                "2013/04/20130408_131738.JPG",
                "2000/01/20000101_010101.jpg",
                "2018/03/20180305_093556.gif",
                "2018/09/20180930_165600.mp4",
                "2017/05/20170512_184655.png",
            ],
        ),
    ],
)  # Tests each filetype indiviually and then collectively
def test_sort_images(test_setup, test_extensions, expected_sort) -> None:
    """Test that the tool can sort the images in the test assets directory."""
    # Expand test setup
    tmp_src, tmp_dst, sorter = test_setup

    # Add the tmp directory to the ground truths
    sorted_gt = [os.path.abspath(os.path.join(tmp_dst, gt_path)) for gt_path in expected_sort]

    # Copy test assets to a tmp_path
    for asset in MIXED_TEST_ASSETS:
        shutil.copy2(asset, tmp_src)

    # Run the sorting
    sorter.ext_to_sort = test_extensions
    sorter.find_images()
    sorter.run_parallel_sorting()

    # Find sorted images
    sorted_list = []
    for root_path, __, files in os.walk(tmp_dst):
        for file_name in files:
            sorted_list.append(os.path.join(root_path, file_name))

    # Check sorted images where sorted correctly
    assert set(sorted_list) == set(sorted_gt)


@pytest.mark.parametrize("select_before_analysis", [True, False])
def test_sort_by_day(test_setup, select_before_analysis) -> None:
    """Split consecutive days and keep unsorted files outside the date folders."""
    tmp_src, tmp_dst, sorter = test_setup
    for asset in MIXED_TEST_ASSETS:
        shutil.copy2(asset, tmp_src)

    sorter.ext_to_sort = JPEG_EXTENSIONS + [".png", ".mp4", ".gif"]
    sorter.copy_unsorted = True
    sorter.set_sort_by_day(select_before_analysis)
    sorter.find_images()
    sorter.set_sort_by_day(True)
    sorter.run_parallel_sorting()

    output = Path(tmp_dst)
    assert {p.relative_to(output).as_posix() for p in output.rglob("*") if p.is_file()} == {
        "2000/01/01/20000101_010101.jpg",
        "2013/04/07/20130407_132135.JPG",
        "2013/04/08/20130408_131738.JPG",
        "2017/05/12/20170512_184655.png",
        "2018/03/05/20180305_093556.gif",
        "2018/09/30/20180930_165600.mp4",
        "failed_to_sort/no_exif.jpg",
        "other_files/text.txt",
    }

    sorter.set_sort_by_day(False)
    for index in sorter.sort_list:
        media = sorter.files_list[index]
        assert Path(media.destination_relative_path).as_posix() == media.datetime.strftime("%Y/%m")


@pytest.mark.parametrize(
    "test_extensions",
    [
        (JPEG_EXTENSIONS),
        ([".png"]),
        ([".mp4"]),
        ([".gif"]),
        (JPEG_EXTENSIONS + [".png", ".mp4", ".gif"]),
        ([]),
    ],
)
def test_find_other_files(test_setup, test_extensions) -> None:
    """Test that the tool can find unsorted files in the test assets directory."""
    # Expand test setup
    tmp_path, _, sorter = test_setup

    # Copy test assets to a tmp_path
    tmp_assets = [shutil.copy2(asset, tmp_path) for asset in MIXED_TEST_ASSETS]

    # Run finding tool
    sorter.ext_to_sort = test_extensions
    sorter.find_images()
    sorter_found_list = [sorter.files_list[i].fullpath for i in sorter.other_list]

    # Adjust the assets list for only unsortable files
    unsorted_assets = []
    for asset in tmp_assets:
        if not asset.lower().endswith(tuple(test_extensions)):
            unsorted_assets.append(asset)

    # Ensure finder found images correctly
    assert set(unsorted_assets) == set(sorter_found_list)


@pytest.mark.parametrize(
    "test_extensions,expected_result",
    [
        (
            JPEG_EXTENSIONS,
            [
                "failed_to_sort/no_exif.jpg",
                "2000/01/20000101_010101.jpg",
                "2013/04/20130407_132135.JPG",
                "2013/04/20130408_131738.JPG",
                "other_files/text.txt",
                "other_files/Screenshot 2017-05-12 18.46.55.png",
                "other_files/20180930_165600.mp4",
                "other_files/Animated_2018-0305_093556.gif",
            ],
        ),
        (
            [".png"],
            [
                "other_files/no_exif.jpg",
                "other_files/no_exif20000101-010101.jpg",
                "other_files/pass_0.JPG",
                "other_files/pass_1.JPG",
                "2017/05/20170512_184655.png",
                "other_files/text.txt",
                "other_files/20180930_165600.mp4",
                "other_files/Animated_2018-0305_093556.gif",
            ],
        ),
        (
            [".mp4"],
            [
                "other_files/no_exif.jpg",
                "other_files/no_exif20000101-010101.jpg",
                "other_files/pass_0.JPG",
                "other_files/pass_1.JPG",
                "other_files/Screenshot 2017-05-12 18.46.55.png",
                "other_files/text.txt",
                "2018/09/20180930_165600.mp4",
                "other_files/Animated_2018-0305_093556.gif",
            ],
        ),
        (
            [".gif"],
            [
                "other_files/no_exif.jpg",
                "other_files/no_exif20000101-010101.jpg",
                "other_files/pass_0.JPG",
                "other_files/pass_1.JPG",
                "other_files/Screenshot 2017-05-12 18.46.55.png",
                "other_files/text.txt",
                "other_files/20180930_165600.mp4",
                "2018/03/20180305_093556.gif",
            ],
        ),
        (
            JPEG_EXTENSIONS + [".png", ".mp4", ".gif"],
            [
                "failed_to_sort/no_exif.jpg",
                "2013/04/20130407_132135.JPG",
                "2013/04/20130408_131738.JPG",
                "2000/01/20000101_010101.jpg",
                "2018/03/20180305_093556.gif",
                "2018/09/20180930_165600.mp4",
                "other_files/text.txt",
                "2017/05/20170512_184655.png",
            ],
        ),
        (  # No extensions to sort
            [],
            [
                "other_files/no_exif.jpg",
                "other_files/no_exif20000101-010101.jpg",
                "other_files/pass_0.JPG",
                "other_files/pass_1.JPG",
                "other_files/Screenshot 2017-05-12 18.46.55.png",
                "other_files/text.txt",
                "other_files/20180930_165600.mp4",
                "other_files/Animated_2018-0305_093556.gif",
            ],
        ),
    ],
)  # Tests each filetype indiviually and then collectively
def test_copy_images(test_setup, test_extensions, expected_result) -> None:
    """Test that the tool can copy the unsorted files in the test assets directory.

    When the user selects this option.
    """
    # Expand setup
    tmp_src, tmp_dst, sorter = test_setup

    # Add the tmp directory to the ground truths
    expected_result = [os.path.abspath(os.path.join(tmp_dst, path)) for path in expected_result]

    # Copy test assets to a tmp_path
    for asset in MIXED_TEST_ASSETS:
        shutil.copy2(asset, tmp_src)
    sorter.ext_to_sort = test_extensions
    # Enable the copy feature
    sorter.copy_unsorted = True
    sorter.find_images()

    # Run the copy process
    sorter.run_parallel_sorting()

    # Find sorted files
    sorted_list = []
    for root_path, __, files in os.walk(tmp_dst):
        for file_name in files:
            sorted_list.append(os.path.join(root_path, file_name))

    # Check unsortable files were copied correctly
    assert set(sorted_list) == set(expected_result)


@pytest.mark.parametrize(
    "test_extensions, expected_result, test_assets",
    [
        (  # Test burst shot images are renamed correctly
            JPEG_EXTENSIONS,
            [
                "2013/04/20130408_131738_001.jpeg",
                "2013/04/20130408_131738_002.jpeg",
                "2013/04/20130408_131738_003.jpeg",
                "2013/04/20130408_131738_004.jpeg",
                "2013/04/20130408_131738_005.jpeg",
                "2013/04/20130408_131738_006.jpeg",
                "2013/04/20130408_131738_007.jpeg",
                "2013/04/20130408_131738_008.jpeg",
                "2013/04/20130408_131738_009.jpeg",
            ],
            BURST_TEST_ASSETS,
        ),
        (  # Test that mixed assets without duplicates still behaves correctly
            JPEG_EXTENSIONS + [".png", ".mp4", ".gif"],
            [
                "failed_to_sort/no_exif.jpg",
                "2013/04/20130407_132135.JPG",
                "2013/04/20130408_131738.JPG",
                "2000/01/20000101_010101.jpg",
                "2018/03/20180305_093556.gif",
                "2018/09/20180930_165600.mp4",
                "2017/05/20170512_184655.png",
            ],
            MIXED_TEST_ASSETS,
        ),
    ],
)
def test_rename_duplicates_images(test_setup, test_extensions, expected_result, test_assets) -> None:
    """Test that the tool can rename duplicates in the test assets directory.

    When the user selects this option.
    """
    # Expand test setup
    tmp_src, tmp_dst, sorter = test_setup

    # Add the tmp directory to the ground truths
    expected_result = [os.path.abspath(os.path.join(tmp_dst, path)) for path in expected_result]

    # Copy test assets to a tmp_path
    for asset in test_assets:
        shutil.copy2(asset, tmp_src)
    sorter.ext_to_sort = test_extensions

    # Enable the rename feature
    sorter.rename_duplicates = True
    sorter.find_images()

    # Run the copy process
    sorter.run_parallel_sorting()

    # Find sorted files
    sorted_list = []
    for root_path, __, files in os.walk(tmp_dst):
        for file_name in files:
            sorted_list.append(os.path.join(root_path, file_name))

    # Check duplicate files were copied correctly
    assert set(sorted_list) == set(expected_result)
