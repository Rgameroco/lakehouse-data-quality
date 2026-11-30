from data_quality.adapters.parquet.parquet_table_reader import ParquetTableReader


def test_reads_only_requested_columns_including_hive_partition(sample_silver_dir):
    table = ParquetTableReader(sample_silver_dir).read("contracts", {"award_id", "year"})

    assert set(table.columns) == {"award_id", "year"}
    assert table.row_count == 5
    assert set(table.column("year")) == {2026}


def test_skips_requested_columns_that_do_not_exist(sample_silver_dir):
    table = ParquetTableReader(sample_silver_dir).read("awards", {"award_id", "columna_inexistente"})

    assert set(table.columns) == {"award_id"}


def test_can_read_only_the_row_count(sample_silver_dir):
    table = ParquetTableReader(sample_silver_dir).read("parties", set())

    assert table.columns == {}
    assert table.row_count == 11


def test_returns_none_for_a_missing_table(tmp_path):
    assert ParquetTableReader(tmp_path).read("tenders", {"ocid"}) is None
