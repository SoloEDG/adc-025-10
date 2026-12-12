# XML流式选择与子树提取引擎 · adc-025

Python3.9+，仅标准库，CPU真实XML字节流。`make check`；`make bench`；`make verify`；例如 `printf '<r><item>ok</item></r>' | python3 -m xmlstream --query '//item' --chunk 1`。

支持XML1.0的UTF-8及带声明/BOM的UTF-16输入；增量解码和词法由Expat承担，不自行仿造XML词法。DTD、外部实体/网络资源全部拒绝；支持内置实体、字符引用、CDATA；提取结果保留元素、属性与文本，注释、处理指令和原始词法拼写不作为结果契约。引号样式、CDATA边界、空元素写法可规范化；不是原文切片或完整XPath实现。

查询子集严格限定：绝对路径，child `/`、任意深度后代 `//`，ASCII起始的QName或 `*` 名称测试，以及每步至多一个 `[@QName='常量']` 或双引号同义谓词；常量不能包含引号。静态前缀映射由Engine构造时显式提供，无前缀查询名表示无命名空间，和输入默认命名空间无关；无前缀属性总是无命名空间。其他表达式明确拒绝，不能默默降级。查询例：`//n:item[@id='7']` 配合 `{'n':'urn:items'}`。不支持位置、文本、子元素、兄弟轴、聚合、动态变量等。

`Engine({query_id:expression}, bindings, mode='subtree'|'document')`；`feed(bytes)`返回本次可交付结果列表，`finish()`结束并验证文档。Result包含节点开始序号、query_id、展开名、独立可解析的逻辑子树、confirmation与document_id。全局结果按节点开始顺序，同节点多个查询按注册顺序；同查询同节点只报一次。父节点候选未闭合会阻塞晚开始的已闭合后代。

两种**显式**确认模式：

* `subtree`（缺省，保持原语义）：结果一交付即为 `subtree_closed`，只代表局部子树已闭合，不承诺整文档有效。后续畸形输入使解析器终止，清理未交付载荷；已交付结果保持原来的局部确认，调用者不能把它当作整文档提交。
* `document`（整文档确认）：结果仍可流式领取，但状态为 `document_pending`，并携带同一 `document_id`。只有输入结束且完整XML验证成功的 `finish()` 才把**同一批**已交付结果就地置为 `document_confirmed`；`engine.confirmed` 给出确认后的有序身份 `(node_id, query, expanded_name)`，与一次性完整提取的顺序一致。末尾畸形、截断或外部资源声明均置为 `document_failed` 并抛 `DocumentFailure`（携带 `document_id`、`document_state` 与已交付身份 `issued`），绝不会因“所有选中子树已闭合”而在输入结束前提交。确认不复用或重读源字节，也不复制载荷。

调用者可以延迟读取某次 `feed` 的返回、提前释放句柄，或保留部分结果直到文档终止；确认状态由每文档共享的常量大小状态决定，这些操作都不能改变最终有效性。`finish()` 重复调用只抛错，不会产生第二次确认或重复结果；失败后或结束后 `feed` 不再被接受。独立输入的 engine 互不污染：各自 `document_id` 不同，一个失败不会影响另一个。引擎不保存已交付结果的强引用或历史载荷。

命名空间以URI字符串逐字比较，不进行URL归一化或网络访问。进入元素时先应用其声明，再解析元素和全部属性；验证未绑定前缀、保留绑定及展开名重复属性。抽取根补齐当时有效的命名空间声明，内部声明保持各自作用域。不会解释普通属性值中的QName，也不会自动物化祖先xml:base/xml:lang/xml:space；这是明确保留的扩展空间。

真实模块及所有权：lexer维护不完整词法和终态/错误；namespaces管理绑定栈与展开名；structure维护合法元素帧及展开属性唯一性；query编译静态表达式；matching针对活跃祖先链执行路径；retention拥有被选中子树的序列化片段及存活字节量；results拥有结果候选、已闭合但受顺序阻塞的载荷、每文档确认状态及紧凑的已交付身份记录（定宽数组，不为每个结果保留元组）。Engine只编排事件，不计第八个模块。多个查询命中同一节点共享其当前结果载荷，不同嵌套选中根仍分别保留副本。没有完整DOM，也没有补入未来内容谓词、磁盘溢写、动态查询或检查点答案。

两条模式都可用 `python3 -m xmlstream --mode document` 在CLI中显式选择。

基准固定负载由benchmarks/run.py生成，预热1次、测5次，保留全部轮次，耗时取中位数，峰值取每轮tracemalloc实际峰值；包括驱动持有的当前输入块和尚未返回的结果，已交付且立即消费的结果不留历史，生成器不预存整份大输入。另测完整ElementTree作为集中参照，二者都处理同一输入语义，不能以进程RSS替代追踪分配，也不把CPU测量外推为生产SLO。

`make verify`（`benchmarks/verify_document_mode.py`）用约8 MiB、20000个小结果对照正常结束与末尾畸形：确认从未在输入结束前出现，无效输入没有任何可误认的成功提交，已读取结果的失败身份可追溯；保留全部已交付载荷与确认记录时，五轮峰值不高于“完整缓存文档再最后提取”的参照，最后一个输入字节到确认/否定的时间不高于同文档完整验证参照，且确认不额外消费源字节。

参考规范：Namespaces in XML1.0 https://www.w3.org/TR/xml-names/ 及XPath3.1 https://www.w3.org/TR/xpath-31/ 。只实现上述明确子集。源码原创，合成夹具，MIT。
