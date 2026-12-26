"""ROOT's RNTuple API: models, writers and readers, as macros and PyROOT scripts use them.

``ROOT::RNTupleModel``, ``RNTupleWriter``, ``RNTupleParallelWriter`` and
``RNTupleReader`` over :mod:`xrdroot.rntuple`, which reads and writes the
format: a model's fields and the entry holding their values, filled an
entry at a time and gathered a cluster at a time; read back by entry, by
view, and printed as ROOT prints them.
"""

from __future__ import annotations

from typing import Any

from . import pages as _pages
from .attributes import (
    RNTupleAttrPendingRange,
    RNTupleAttrRange,
    RNTupleAttrSetDescriptor,
    RNTupleAttrSetReader,
    RNTupleAttrSetWriter,
)
from .browsing import BrowseRNTuple, RNTuple
from .descriptor import (
    CloneDescriptorSchema,
    ENTupleStructure,
    RClusterDescriptor,
    RClusterDescriptorBuilder,
    RClusterGroupDescriptor,
    RClusterGroupDescriptorBuilder,
    RColumnDescriptorBuilder,
    RExtraTypeInfoDescriptor,
    RExtraTypeInfoDescriptorBuilder,
    RFieldDescriptorBuilder,
    RNTupleDescriptorBuilder,
    RNTupleLocator,
    RNTupleLocatorObject64,
)
from .fields import RFieldPtr, needs_meta_name_as_alias, normalised_name
from .importer import (
    ENTupleInspectorHist,
    ENTupleInspectorPrintFormat,
    ENTupleMergingMode,
    RNTupleExporter,
    RNTupleImporter,
    RNTupleInspector,
    RNTupleMergeOptions,
    RNTupleMerger,
    ToString,
)
from .join import RNTupleJoinTable
from .metrics import Detail
from .model import (
    ENTupleColumnType,
    RArrayAsRVecField,
    RArrayField,
    RAtomicField,
    REntry,
    RException,
    RField,
    RFieldBase,
    RFieldRepresentationModifier,
    RFieldToken,
    RFieldZero,
    RMapField,
    RNTupleModel,
    ROptionalField,
    RPairField,
    RRealField,
    RRecordField,
    RRVecField,
    RSetField,
    RSimpleField,
    RStreamerField,
    RTupleField,
    RVariantField,
    RVectorField,
)
from .pages import DescriptorId_t, RNTupleAttrSetDescriptorBuilder, RPage, RPageStorage
from .processor import (
    RNTupleOpenSpec,
    RNTupleProcessor,
    RNTupleProcessorOptionalPtr,
    RNTupleProcessorProvenance,
)
from .rawfile import (
    EHTTPCredentialsType,
    RCurlConnection,
    RRawFileCurl,
    RRawFileDavix,
    RRawFileNetXNG,
    RRawFileUnix,
    RS3Credentials,
)
from .reading import (
    ENTupleInfo,
    GetProjectedFieldsOfModel,
    RNTupleDescriptor,
    RNTupleReader,
    RNTupleView,
    RPageSourceFile,
    RProjectedFields,
)
from .serialize import (
    EDescriptorDeserializeMode,
    EExtraTypeInfoIds,
    RByteSwap,
    RClusterGroup,
    RClusterSummary,
    REnvelopeLink,
    RNTupleSerializer,
)
from .views import (
    RNTupleCollectionView,
    RNTupleLocalIndex,
    RNTupleLocalRange,
    RNTupleReadOptions,
    kInvalidDescriptorId,
)
from .visitors import (
    RFieldVisitor,
    RPrepareVisitor,
    RPrintSchemaVisitor,
    type_trace_report,
)
from .writing import (
    RMiniFileReader,
    RNTupleFileWriter,
    RNTupleFillContext,
    RNTupleFillStatus,
    RNTupleParallelWriter,
    RNTupleWriteOptions,
    RNTupleWriteOptionsManip,
    RNTupleWriter,
    RPagePersistentSink,
    RPageSinkFile,
    RRawFile,
)
from .zip import (
    MakeUninitArray,
    R__getCompressionAlgorithm,
    RNTupleCompressor,
    RNTupleDecompressor,
    kMAXZIPBUF,
)

__all__ = [
    "RException",
    "RNTuple",
    "BrowseRNTuple",
    "ENTupleColumnType",
    "ENTupleStructure",
    "RNTupleLocator",
    "RNTupleLocatorObject64",
    "RClusterDescriptor",
    "RClusterGroupDescriptor",
    "RExtraTypeInfoDescriptor",
    "RNTupleSerializer",
    "RByteSwap",
    "EExtraTypeInfoIds",
    "RClusterSummary",
    "RClusterGroup",
    "REnvelopeLink",
    "EDescriptorDeserializeMode",
    "RNTupleModel",
    "REntry",
    "RField",
    "RStreamerField",
    "RFieldBase",
    "RFieldZero",
    "RAtomicField",
    "RVectorField",
    "RRVecField",
    "ROptionalField",
    "RVariantField",
    "RTupleField",
    "RPairField",
    "RArrayField",
    "RArrayAsRVecField",
    "RSetField",
    "RMapField",
    "RRealField",
    "RRecordField",
    "RSimpleField",
    "RFieldPtr",
    "RFieldToken",
    "RNTupleWriter",
    "RPageSinkFile",
    "RPageSourceFile",
    "RNTupleWriteOptions",
    "RNTupleFileWriter",
    "RNTupleWriteOptionsManip",
    "RMiniFileReader",
    "RRawFile",
    "RRawFileCurl",
    "RRawFileDavix",
    "RRawFileNetXNG",
    "RRawFileUnix",
    "RCurlConnection",
    "RNTupleParallelWriter",
    "RNTupleFillContext",
    "RNTupleFillStatus",
    "RNTupleReader",
    "RNTupleView",
    "RNTupleDescriptor",
    "RNTupleJoinTable",
    "RNTupleInspector",
    "RNTupleMerger",
    "R__getCompressionAlgorithm",
    "RNTupleMergeOptions",
    "ToString",
    "ENTupleInfo",
    "RNTupleOpenSpec",
    "RNTupleProcessor",
    "RNTupleProcessorOptionalPtr",
    "RNTupleProcessorProvenance",
    "RNTupleReadOptions",
    "RNTupleCollectionView",
    "RNTupleLocalIndex",
    "RNTupleLocalRange",
    "kInvalidDescriptorId",
    "DescriptorId_t",
    "RPage",
    "RPageStorage",
    "NTupleSize_t",
    "kInvalidNTupleIndex",
    "kMAXZIPBUF",
]

#: What of the above ROOT 6.40 still keeps under ``ROOT::Experimental``.
EXPERIMENTAL: dict[str, Any] = {
    "Detail": Detail,
    "RNTupleProcessor": RNTupleProcessor,
    "RNTupleOpenSpec": RNTupleOpenSpec,
    "RNTupleAttrPendingRange": RNTupleAttrPendingRange,
    "RNTupleAttrRange": RNTupleAttrRange,
    "RNTupleAttrSetDescriptor": RNTupleAttrSetDescriptor,
    "RNTupleAttrSetReader": RNTupleAttrSetReader,
    "RNTupleAttrSetWriter": RNTupleAttrSetWriter,
    "RNTupleImporter": RNTupleImporter,
    "RNTupleInspector": RNTupleInspector,
    "ENTupleInspectorPrintFormat": ENTupleInspectorPrintFormat,
    "ENTupleInspectorHist": ENTupleInspectorHist,
    "RNTupleMerger": RNTupleMerger,
    "RNTupleMergeOptions": RNTupleMergeOptions,
}

#: ``ROOT::NTupleSize_t``: an entry's number, which is a Python ``int``.
NTupleSize_t = int
#: ``ROOT::kInvalidNTupleIndex``: the number no entry has.
kInvalidNTupleIndex = 2**64 - 1

#: ``ROOT::Internal``'s RNTuple names: ROOT 6.40 keeps the page sources, the pages they
#: hand out and the pools that hold them there, and the descriptor builders a test that
#: wants a source without a file builds one with.
INTERNAL: dict[str, Any] = {
    **_pages.INTERNAL,
    "RNTupleFileWriter": RNTupleFileWriter,
    "RNTupleWriteOptionsManip": RNTupleWriteOptionsManip,
    "RMiniFileReader": RMiniFileReader,
    "RRawFile": RRawFile,
    "RRawFileCurl": RRawFileCurl,
    "RRawFileDavix": RRawFileDavix,
    "RRawFileNetXNG": RRawFileNetXNG,
    "RRawFileUnix": RRawFileUnix,
    "RCurlConnection": RCurlConnection,
    "EHTTPCredentialsType": EHTTPCredentialsType,
    "RS3Credentials": RS3Credentials,
    "RNTupleCompressor": RNTupleCompressor,
    "RNTupleDecompressor": RNTupleDecompressor,
    "MakeUninitArray": MakeUninitArray,
    "RFieldVisitor": RFieldVisitor,
    "RPrepareVisitor": RPrepareVisitor,
    "RPrintSchemaVisitor": RPrintSchemaVisitor,
    "RPageSinkFile": RPageSinkFile,
    "RPagePersistentSink": RPagePersistentSink,
    # ``ROOT::Internal::RPageSourceFile`` is the merged one - the reader's entry ranges
    # and sealed pages, on the page machinery a cluster pool reads through - which a
    # program that names the class in full is answered by, as ROOT's one class answers.
    "RPageSourceFile": RPageSourceFile,
    "GetRenormalizedTypeName": normalised_name,
    "GetTypeTraceReport": type_trace_report,
    "NeedsMetaNameAsAlias": needs_meta_name_as_alias,
    "GetProjectedFieldsOfModel": GetProjectedFieldsOfModel,
    "CloneDescriptorSchema": CloneDescriptorSchema,
    "RProjectedFields": RProjectedFields,
    "RNTupleSerializer": RNTupleSerializer,
    "RFieldRepresentationModifier": RFieldRepresentationModifier,
    "RColumnDescriptorBuilder": RColumnDescriptorBuilder,
    "RFieldDescriptorBuilder": RFieldDescriptorBuilder,
    "RNTupleDescriptorBuilder": RNTupleDescriptorBuilder,
    "RClusterDescriptorBuilder": RClusterDescriptorBuilder,
    "RClusterGroupDescriptorBuilder": RClusterGroupDescriptorBuilder,
    "RExtraTypeInfoDescriptorBuilder": RExtraTypeInfoDescriptorBuilder,
}

#: ``ROOT::Experimental::Internal``'s: what a join and a descriptor builder are kept under.
EXPERIMENTAL_INTERNAL: dict[str, Any] = {
    "RNTupleExporter": RNTupleExporter,
    "RNTupleJoinTable": RNTupleJoinTable,
    "Detail": Detail,
    "RNTupleMerger": RNTupleMerger,
    "RNTupleMergeOptions": RNTupleMergeOptions,
    "RNTupleAttrSetDescriptorBuilder": RNTupleAttrSetDescriptorBuilder,
    "ENTupleMergingMode": ENTupleMergingMode,
}


def install() -> None:
    """Put these names into the ``Internal`` namespaces that answer for them.

    ROOT keeps ``RPageSource`` in ``ROOT::Internal`` and a join table in
    ``ROOT::Experimental::Internal``, and a translated macro asks for them by those
    qualified names, so each namespace is given what belongs to the RNTuple here -
    this module being where those classes are - rather than in the namespace modules,
    which would then have to know the RNTuple.
    """
    from ..core.system import Internal as core_internal
    from ..histv7 import Internal as experimental_internal

    for namespace, names in ((core_internal, INTERNAL),
                             (experimental_internal, EXPERIMENTAL_INTERNAL)):  # fmt: skip
        for name, value in names.items():
            setattr(namespace, name, value)


install()
