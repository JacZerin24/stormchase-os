import unittest
from datetime import datetime, timezone
from pipelines.rrfs_refs_inventory import parse_listing, select, inspect_index, probe, survey

RUN = datetime(2026, 12, 24, 6, tzinfo=timezone.utc)
PREFIX = "rrfs.20261224/06/"
KEY = PREFIX+"rrfs.t06z.2dfld.3km.f004.conus.grib2"
IDX = b"1:0:d=2026122406:TMP:2 m above ground:4 hour fcst:\n2:100:d=2026122406:REFC:entire atmosphere:4 hour fcst:\n"

def xml(prefix, objects, truncated="false"):
    contents = "".join(f"<Contents><Key>{k}</Key><Size>{n}</Size></Contents>" for k,n in objects)
    return (f'<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/"><Prefix>{prefix}</Prefix>'
            f'<IsTruncated>{truncated}</IsTruncated>{contents}</ListBucketResult>').encode()

class InventoryTests(unittest.TestCase):
    def test_list_and_pair(self):
        rows, truncated = parse_listing(xml(PREFIX, [(KEY,1000),(KEY+".idx",len(IDX))]), PREFIX)
        self.assertFalse(truncated)
        self.assertEqual(select(rows,"rrfs",RUN)[0],4)
        self.assertIsNone(select(rows[:1],"rrfs",RUN))

    def test_prefix_and_truncation(self):
        with self.assertRaises(ValueError):
            parse_listing(xml("wrong", []), PREFIX)
        rows, truncated = parse_listing(xml(PREFIX, [], "true"), PREFIX)
        self.assertTrue(truncated)

    def test_rrfs_index(self):
        x = inspect_index(IDX,RUN,4,1000,"rrfs")
        self.assertEqual(x["candidateFields"][0]["byteEndInclusive"],99)
        self.assertEqual(x["candidateCount"],1)

    def test_refs_raw_semantics(self):
        body = b"1:0:d=2026122406:MXUPHL:5000-2000 m above ground:4 hour fcst:prob >75:Neighborhood Probability\n"
        x = inspect_index(body,RUN,4,1000,"refs")
        self.assertIn("prob >75",x["candidateFields"][0]["raw"])
        self.assertNotIn("probability",x["candidateFields"][0])

    def test_wrong_cycle_and_offsets(self):
        for body in (IDX.replace(b"2026122406",b"2026122400"),IDX.replace(b"2:100",b"2:1000")):
            with self.assertRaises(ValueError):
                inspect_index(body,RUN,4,1000,"rrfs")

    def test_probe_observed_only(self):
        calls = []
        def getter(url,limit):
            calls.append(url)
            return {"state":"received","httpStatus":200}, (IDX if url.endswith(".idx") else xml(PREFIX,[(KEY,1000),(KEY+".idx",len(IDX))]))
        result = probe("rrfs",RUN,getter)
        self.assertEqual(result["state"],"index_observed_only")
        self.assertEqual(len(calls),2)
        self.assertTrue(calls[1].endswith(".idx"))

    def test_failure_is_not_outage(self):
        result = survey(RUN, lambda u,l: ({"state":"source_error","httpStatus":403},None))
        self.assertEqual(len(result["attempts"]),4)
        self.assertTrue(all(x["state"]=="listing_unavailable" for x in result["attempts"]))
        self.assertFalse(result["gribDecoded"])
        self.assertFalse(result["publicationEnabled"])

if __name__ == "__main__":
    unittest.main()
