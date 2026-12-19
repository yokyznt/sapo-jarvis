import sys

import onnx

g = onnx.load(sys.argv[1]).graph
print([(i.name, list(i.dims)) for i in g.initializer])
