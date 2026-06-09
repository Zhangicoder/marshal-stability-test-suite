# 最终报告：Python `marshal` 模块稳定性与正确性测试

代码仓库：`https://github.com/Zhangicoder/marshal-stability-test-suite`

## 1. 项目概要

Python 的 `marshal` 模块用于序列化和反序列化一部分 Python 内部对象类型。它主要服务于 Python 自身，例如读写 `.pyc` 字节码文件。与 `json` 或 `pickle` 不同，`marshal` 并不是面向长期数据交换的稳定格式。Python 官方也说明，`marshal` 格式可能会在不同 Python 版本之间发生变化。

本项目关注的问题是：对于同一个受支持的 Python 输入对象，多次调用 `marshal.dumps()` 是否总能得到完全相同的二进制字节流。这里的“相同”不是逻辑等价，而是字节级别完全一致。因此，测试中使用 SHA-256 哈希来判断序列化输出是否一致。

测试套件使用 `pytest` 编写，覆盖以下方面：

- 同一进程内重复序列化的确定性；
- 不同子进程中序列化结果是否一致；
- `PYTHONHASHSEED` 改变时结果是否稳定；
- `marshal.dumps()` 与 `marshal.loads()` 的往返正确性；
- 浮点特殊值，例如 `NaN`、`Inf` 和 `-Inf`；
- 空集合、边界大小集合和较大集合；
- 递归结构和共享引用；
- `code` object 的序列化与反序列化；
- `.pyc` 文件中 marshal payload 的读取与稳定性；
- 不支持对象和损坏输入流的异常处理；
- 基于固定随机种子的 fuzz-style 测试。

此外，项目包含 GitHub Actions 配置，在 Ubuntu、macOS、Windows 以及 Python 3.10、3.11、3.12、3.13 上运行测试。当前仓库中的 12 个 CI 任务均已通过。

## 2. 测试策略

### 2.1 等价类划分

`marshal` 对不同类型使用不同的编码逻辑，因此测试输入首先按照对象类型划分等价类。测试覆盖的主要等价类包括：

- 单例值：`None`、`StopIteration`、`Ellipsis`；
- 布尔值：`True`、`False`；
- 整数：零、正数、负数、大整数；
- 浮点数：普通浮点数、正负零、无穷大、NaN；
- 字符串和字节串；
- 列表、元组、字典、集合、不可变集合；
- 嵌套容器；
- 递归容器；
- 共享引用结构；
- `code` object；
- 不支持的对象。

选择等价类划分的原因是，穷举所有 Python 对象不现实。通过为每个主要类型类别选择代表性输入，可以覆盖 `marshal` 的核心行为路径。

### 2.2 边界值分析

边界值测试主要覆盖集合大小、整数范围和损坏输入流。集合测试包括空集合、单元素集合、大小为 255 和 256 的集合，以及大小为 1024 的较大集合。整数测试包括 `0`、`1`、`-1`、32 位边界值和超过 64 位范围的大整数。

使用边界值分析是因为序列化格式通常在长度字段、整数编码范围、容器大小等位置出现边界行为。如果存在长度计算错误、截断、溢出或编码策略切换问题，边界附近更容易暴露。

### 2.3 Fuzzing

测试套件包含一个固定随机种子的 fuzz-style 测试。它会随机生成 `marshal` 支持的无环对象，例如整数、浮点数、字符串、字节串、列表、元组、字典和不可变集合。

每个随机生成的对象都会执行两类检查：

1. 多次调用 `marshal.dumps()`，确认二进制输出完全一致；
2. 调用 `marshal.loads(marshal.dumps(x))`，确认反序列化结果与原对象等价。

另外，项目增加了随机损坏字节流测试，用于验证 `marshal.loads()` 不会把明显随机的非法输入错误地当成同一字节流的合法序列化结果。

这里没有使用完全随机且不可复现的 fuzzing，因为作业测试需要稳定、可重复。如果使用不固定随机种子，失败用例可能难以重现和调试。

### 2.4 变形测试

项目使用子进程执行相同 fixture 的序列化，并比较 SHA-256 哈希。这里的变形关系是：

> 同一个解释器版本下，不同 Python 进程对同一个输入对象进行 marshal 序列化，应该产生相同的字节流。

另外，测试还改变 `PYTHONHASHSEED`，验证选定的字典、集合、嵌套容器等 fixture 是否受到哈希随机化影响。

这个策略很重要，因为 Python 的哈希随机化可能影响普通程序中集合或字典的迭代顺序。如果 `marshal` 在这些情况下输出不稳定，就可能出现相同输入在不同进程中产生不同字节流的问题。

### 2.5 白盒启发式测试

本项目主要是黑盒测试，但测试设计参考了 CPython 中 `Python/marshal.c` 的实现特征。测试重点覆盖：

- 类型标签编码；
- 长度字段；
- 浮点编码；
- 递归对象引用跟踪；
- 共享引用处理；
- `code` object 处理；
- `.pyc` 文件中的 marshal payload；
- 不支持对象的错误路径；
- 损坏输入流的错误路径。

本项目没有实现真正的 all-definitions 或 all-uses 覆盖率，因为这需要对 CPython 源码进行插桩和覆盖率分析，超出了本项目范围。不过，当前测试用例已经覆盖了 `marshal` 模块的主要行为类别和高风险路径。

### 2.6 真实使用场景测试

`marshal` 最重要的实际用途之一是保存 `.pyc` 文件中的 code object。因此，项目增加了两类真实场景测试：

- 使用 `compile()` 生成 code object，然后通过 `marshal.dumps()` 和 `marshal.loads()` 验证其稳定性和可执行性；
- 使用 `py_compile` 编译 `.py` 文件，读取 `.pyc` 文件，跳过 16 字节文件头后解析 marshal payload，验证其可以还原为可执行 code object。

这类测试让项目不只停留在普通数据结构，还覆盖了 `marshal` 的核心实际用途。

## 3. 可追踪性矩阵

| 需求 / 风险 | 对应测试用例 | 测试技术 | 期望结果 |
| --- | --- | --- | --- |
| 同一进程内，同一输入产生相同字节流 | `test_supported_atoms_are_byte_stable_within_process`、fuzz 测试 | 等价类划分、fuzzing | 多次 `marshal.dumps()` 输出完全一致 |
| 不同子进程中，同一输入产生相同字节流 | `test_named_fixtures_are_stable_across_subprocesses` | 变形测试 | 所有子进程 SHA-256 哈希一致 |
| 哈希随机化不影响选定 fixture | `test_hash_seed_does_not_change_supported_fixtures` | 变形测试 | 不同 `PYTHONHASHSEED` 下哈希一致 |
| 支持对象可以正确反序列化 | `test_round_trip_preserves_supported_values`、fuzz 测试 | 等价类划分、fuzzing | `marshal.loads(marshal.dumps(x))` 与 `x` 等价 |
| 浮点特殊值处理正确 | `test_nan_round_trip_remains_nan_and_byte_stable`、`test_distinct_nan_payloads_are_not_normalized` | 特殊值测试、边界测试 | NaN 仍为 NaN，同一 NaN 重复序列化稳定 |
| 空集合和较大集合稳定 | `test_collection_size_boundaries_are_stable` | 边界值分析 | 字节流稳定，反序列化正确 |
| 递归结构可恢复 | `test_recursive_list_is_reconstructed`、`test_recursive_dict_is_reconstructed` | 白盒启发式结构测试 | 反序列化后仍保持循环引用 |
| 共享引用可保留 | `test_shared_reference_identity_is_preserved` | 白盒启发式结构测试 | 反序列化后共享对象仍为同一对象 |
| 不支持对象应被拒绝 | `test_unsupported_object_raises_value_error` | 负向测试 | 抛出 `ValueError` |
| 截断输入流应报错 | `test_truncated_stream_raises_eof_error` | 健壮性测试 | 抛出 `EOFError` |
| code object 可稳定序列化 | `test_code_object_is_stable_and_round_trips` | 真实场景测试 | 反序列化后仍为可执行 code object |
| `.pyc` marshal payload 可正确读取 | `test_pyc_marshal_payload_loads_to_code_object` | 真实场景测试 | `.pyc` payload 可还原为 code object |
| 重复编译的 `.pyc` payload 稳定 | `test_recompiled_pyc_marshal_payload_is_stable` | 稳定性测试 | 相同源码重复编译后 marshal payload 哈希一致 |
| 损坏字节流应被安全处理 | `test_malformed_streams_raise_clean_exceptions`、`test_random_malformed_streams_do_not_load_successfully` | 健壮性测试、随机测试 | 抛出清晰异常，或无法作为相同字节流成功往返 |

## 4. 测试发现

在本项目选定的测试输入范围内，没有发现 `marshal.dumps()` 的字节级非确定性问题。同一进程内重复序列化，以及不同子进程中序列化，均产生相同的 SHA-256 哈希。

GitHub Actions 的跨平台测试也已通过。测试矩阵包括：

- Ubuntu + Python 3.10、3.11、3.12、3.13；
- macOS + Python 3.10、3.11、3.12、3.13；
- Windows + Python 3.10、3.11、3.12、3.13。

所有 12 个 CI 任务均通过，说明当前测试套件在主流操作系统和多个 Python 版本上都可以成功运行。

测试确认了递归结构和共享引用的正确性。递归列表、递归字典在反序列化后仍能保持循环引用；包含同一个共享列表的结构在反序列化后也仍然保持共享身份。

新增的 code object 测试表明，`compile()` 生成的 code object 可以通过 `marshal` 稳定序列化，并且反序列化后仍可执行。`.pyc` 测试表明，跳过 `.pyc` 文件头后，剩余的 marshal payload 可以被 `marshal.loads()` 正确读取为 code object。相同源码重复编译后，marshal payload 的哈希在测试环境中保持一致。

关于 NaN，有一个值得注意的观察：同一个 NaN 值重复序列化是稳定的，但是正 NaN 和负 NaN 的 marshal 字节流不同。这不一定是 bug，因为本项目定义的“相同”是字节级相同，而不是数学意义上的等价。NaN 的符号和底层二进制表示会影响最终字节流。

对于不支持的对象，`marshal.dumps()` 会抛出 `ValueError`。对于被截断的 marshal 字节流，`marshal.loads()` 会抛出 `EOFError`。新增的损坏输入测试也显示，空字节、非法类型标签、损坏长度字段和随机字节流会被清晰拒绝，或者无法作为相同字节流完成往返。

## 5. 局限性

第一，测试套件虽然已经通过 GitHub Actions 在多个操作系统和 Python 版本上运行，但它仍然不能证明所有未来版本的 `marshal` 都稳定。Python 官方并不承诺 `marshal` 格式跨版本稳定，因此不同 Python 大版本之间出现字节流差异是允许的。

第二，fuzzing 是有限且固定种子的。这样可以保证测试可复现，但输入空间仍然有限。更彻底的测试可以加入长时间运行的随机 fuzzing，或者使用 Hypothesis 等性质测试工具。

第三，本项目没有对 CPython 源码进行插桩，因此不能声称达到 `Python/marshal.c` 的 all-definitions 或 all-uses 覆盖率。测试只是根据实现特征设计了白盒启发式用例。

第四，超大对象没有被激进测试。原因是极大列表、字典或字节串可能消耗大量内存，拖慢 CI，甚至导致测试环境不稳定。后续可以单独增加 stress test 配置，用于测试极端规模数据。

第五，`.pyc` 测试主要关注 marshal payload，而不是证明整个 `.pyc` 文件完全字节一致。这是有意为之，因为 `.pyc` 文件头可能包含与 marshal payload 无关的元数据。

## 6. 运行方式

安装依赖：

```bash
python -m pip install -r requirements.txt
```

运行测试：

```bash
python -m pytest
```

运行 PEP 8 风格检查：

```bash
python -m pycodestyle tests tools
```

在 GitHub 仓库中，`.github/workflows/tests.yml` 会自动执行上述检查，并在多个操作系统和 Python 版本上运行测试。

## 7. 结论

本项目通过等价类划分、边界值分析、变形测试、负向测试、白盒启发式测试、真实使用场景测试和固定种子 fuzzing，对 Python `marshal` 模块进行了稳定性与正确性验证。

在当前测试范围内，没有发现同一输入产生不同 marshal 字节流的问题。测试结果表明，`marshal` 对选定的受支持对象、code object 以及 `.pyc` marshal payload 在同一解释器版本和主流平台上具有良好的字节级稳定性。同时，测试也说明 `marshal` 对递归结构、共享引用、特殊浮点值和异常输入具有符合预期的行为。

不过，由于 `marshal` 格式本身不保证跨 Python 版本稳定，本测试套件的结论应理解为“在所测试的版本、平台和输入范围内稳定”，而不是对所有 Python 版本和所有可能对象作出绝对保证。
