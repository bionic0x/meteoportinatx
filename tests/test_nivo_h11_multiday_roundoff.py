import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
# Core tests must remain dependency free; dedicated CI imports complete H11 stack.
class RoundoffContract(unittest.TestCase):
    def test_roundoff_in_source(self):
        import ast
        path=Path(__file__).resolve().parents[1]/"scripts"/"nivo_h11_multiday.py"
        tree=ast.parse(path.read_text())
        node=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=="saturated_roundoff")
        module=ast.Module(body=[node],type_ignores=[]); ns={}
        exec(compile(module,str(path),"exec"),ns)
        f=ns["saturated_roundoff"]
        self.assertEqual(f({"air_c":-8.2,"dewpoint_c":-8.2+1e-14})["dewpoint_c"],-8.2)
        with self.assertRaises(ValueError):
            f({"air_c":-8.2,"dewpoint_c":-8.1})
if __name__=="__main__":unittest.main()
