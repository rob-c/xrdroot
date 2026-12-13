"""Proxy builders: what draws a collection, a product of it for each kind of view.

A builder is told of a collection and asked for products, each an element a scene is given. Built,
a product holds what the macro's subclass makes of the objects; the projections of a product
already in a scene are made with it. The simple builder holds each object's elements in a compound
of its own, which is kept for another object when the collection is filled again: the elements go
and the compounds stay, taken in order.
"""

from __future__ import annotations

from functools import wraps
from typing import Any, TypeAlias

from .base import Rooted
from .compound import REveCompound
from .tables import REveDataColumn, REveDataTable

__all__ = ["REveCollectionCompound", "REveDataProxyBuilderBase", "REveDataSimpleProxyBuilder",
           "REveDataSimpleProxyBuilderTemplate", "REveTableProxyBuilder",
           "REveViewContext"]  # fmt: skip


class REveViewContext(Rooted):
    """``REveViewContext``: what the views share: the detector's size, a propagator, tables."""

    def __init__(self) -> None:
        self.m_R = self.m_Z = 100.0
        self.m_trackPropagator: Any = None
        self.fTableInfo: Any = None

    def SetBarrel(self, radius: Any, depth: Any) -> None:
        self.m_R, self.m_Z = float(radius), float(depth)

    def GetMaxR(self) -> float:
        return self.m_R

    def GetMaxZ(self) -> float:
        return self.m_Z

    def SetTrackPropagator(self, propagator: Any) -> None:
        self.m_trackPropagator = propagator

    def GetPropagator(self) -> Any:
        return self.m_trackPropagator

    def SetTableViewInfo(self, info: Any) -> None:
        self.fTableInfo = info

    def GetTableViewInfo(self) -> Any:
        return self.fTableInfo


class Product:
    """``REveDataProxyBuilderBase::Product``: the element built for one kind of view."""

    def __init__(self, kind: Any, context: Any) -> None:
        self.m_viewType, self.m_viewContext = str(kind), context
        self.m_elements = REveCompound("ProxyProduct", "", False)
        self.m_elements.IncDenyDestroy()


#: The product's class by a name that :class:`REveDataProxyBuilderBase` has no member of.
Made: TypeAlias = Product


def _projected(elements: Any, branch: Any, at: int | None = None) -> None:
    """Make the projections of a branch just built, under each projection there is of the
    product it is in - or, for what is in a branch used before, under that branch's, the
    ``at``-th."""
    for projected in elements.RefProjecteds():
        manager = projected.GetManager()
        holder = projected.GetProjectedAsElement()
        if at is None:
            manager.SubImportElements(branch, holder)
        else:
            manager.SubImportChildren(branch, holder.RefChildren()[at])


def _of_one_product(cls: type, name: str) -> None:
    """A subclass's method of one product, called without one, is the base's of them all.

    C++ has two overloads, of which a subclass overrides the second; Python has the one name."""
    own = cls.__dict__.get(name)
    if own is None:
        return

    @wraps(own)
    def either(self: Any, *given: Any) -> None:
        if len(given) == OVERLOADS[name]:
            getattr(REveDataProxyBuilderBase, name)(self, *given)
        else:
            own(self, *given)

    setattr(cls, name, either)


#: The methods that change every product or, told of one, that one: how many arguments the first
#: of the two has.
OVERLOADS = {"ModelChanges": 1, "FillImpliedSelected": 2}


class REveDataProxyBuilderBase(Rooted):
    """``REveDataProxyBuilderBase``: the products of a collection, built by a subclass."""

    Product = Product

    def __init_subclass__(cls, **named: Any) -> None:
        super().__init_subclass__(**named)
        for name in OVERLOADS:
            _of_one_product(cls, name)

    def __init__(self) -> None:
        self.m_products: list[Made] = []
        self.m_collection: Any = None
        self.m_haveWindow = self.m_modelsChanged = False

    def Collection(self) -> Any:
        return self.m_collection

    def SetCollection(self, collection: Any) -> None:
        self.m_collection = collection

    def CollectionBeingDestroyed(self, collection: Any) -> None:
        del collection
        self.CleanLocal()
        self.m_collection, self.m_products = None, []

    def GetHaveAWindow(self) -> bool:
        return self.m_haveWindow

    def SetHaveAWindow(self, on: Any) -> None:
        self.m_haveWindow = bool(on)

    def HaveSingleProduct(self) -> bool:
        """``HaveSingleProduct``: is one product given to every view, or each its own?"""
        return True

    def CreateProduct(self, kind: Any, context: Any) -> Any:
        """``CreateProduct``: the element to put in the scene of a kind of view."""
        if self.HaveSingleProduct() and self.m_products:
            return self.m_products[-1].m_elements
        product = Product(kind, context)
        self.m_products.append(product)
        if self.m_collection is not None:
            product.m_elements.SetName(f"product {self.m_collection.GetName()} viewtype {kind}")
        return product.m_elements

    def Build(self) -> None:
        """``Build``: make every product again, and the projections there are of it."""
        if self.m_collection is None:
            return
        self.Clean()
        for product in self.m_products:
            elements = product.m_elements
            before = elements.NumChildren()
            self._build(product)
            for at, branch in enumerate(elements.RefChildren()):
                _projected(elements, branch, at if at < before else None)

    def _build(self, product: Made) -> None:
        if self.HaveSingleProduct():
            self.BuildProduct(self.m_collection, product.m_elements, product.m_viewContext)
        else:
            self.BuildProductViewType(self.m_collection, product.m_elements, product.m_viewType,
                                      product.m_viewContext)  # fmt: skip

    def BuildProduct(self, collection: Any, product: Any, context: Any) -> None:
        """``BuildProduct``: a subclass's: fill the product every view shows."""
        raise RuntimeError("virtual build(const REveEventItem*, REveElementList*, const "
                           "REveViewContext*) not implemented by inherited class")

    def BuildProductViewType(self, collection: Any, product: Any, kind: Any, context: Any) -> None:
        """``BuildProductViewType``: a subclass's: fill the product of one kind of view."""
        raise RuntimeError("virtual buildViewType(const REveEventItem*, REveElementList*, "
                           "FWViewType::EType, const REveViewContext*) not implemented by "
                           "inherited class")

    def ModelChanges(self, numbers: Any, product: Any = None) -> None:
        """``ModelChanges``: those objects are shown otherwise: change every product, or the
        one named, which is for a subclass to do."""
        if product is not None:
            raise RuntimeError("REveDataProxyBuilderBase::ModelChanges(const Ids_t&, Product*) "
                               "is for the inherited class to implement.")
        self.m_modelsChanged = not self.m_haveWindow
        if self.m_haveWindow:
            for one in self.m_products:
                self.ModelChanges(numbers, one)

    def FillImpliedSelected(self, implied: Any, numbers: Any, product: Any = None) -> None:
        """``FillImpliedSelected``: the elements that stand for those objects, in every product,
        or in the one named, where a subclass knows of any."""
        if product is None:
            for one in self.m_products:
                self.FillImpliedSelected(implied, numbers, one)

    def VisibilityModelChanges(self, number: int, elements: Any, kind: Any, context: Any) -> bool:
        del number, elements, kind, context
        return False

    def LocalModelChanges(self, number: int, element: Any, context: Any) -> None:
        """``LocalModelChanges``: a subclass's: what else of an object's element changes."""

    def ScaleProduct(self, element: Any, kind: Any) -> None:
        """``ScaleProduct``: a subclass's: draw a product to the view's new scale."""

    def ScaleChanged(self) -> None:
        for product in self.m_products:
            self.ScaleProduct(product.m_elements, product.m_viewType)

    def SetupElement(self, element: Any, color: Any = True) -> None:
        """``SetupElement``: be picked as the object, and be coloured as the collection."""
        element.CSCTakeMotherAsMaster()
        element.SetPickable(True)
        if color:
            element.CSCApplyMainColorToMatchingChildren()
            element.CSCApplyMainTransparencyToMatchingChildren()
            element.SetMainColor(self.m_collection.GetMainColor())
            element.SetMainTransparency(self.m_collection.GetMainTransparency())

    def SetupAddElement(self, element: Any, parent: Any, color: Any = True) -> None:
        self.SetupElement(element, color)
        element.SetName(parent.GetName())
        parent.AddElement(element)

    def Clean(self) -> None:
        for product in self.m_products:
            product.m_elements.DestroyElements()
        self.CleanLocal()

    def CleanLocal(self) -> None:
        """``CleanLocal``: a subclass's: what else is to go before a product is built again."""


class REveCollectionCompound(REveCompound):
    """``REveCollectionCompound``: what stands for one object, picked as the item it is."""

    def __init__(self, collection: Any) -> None:
        super().__init__("CollectionCompound", "", True)
        self.fCollection = collection
        self.fUsed = False
        self.fNumber = -1

    def GetSelectionMaster(self) -> Any:
        """``GetSelectionMaster``: the collection's items, of which this one is the picked."""
        items = self.fCollection.GetItemList()
        items.choose([self.fNumber])
        return items


class REveDataSimpleProxyBuilder(REveDataProxyBuilderBase):
    """``REveDataSimpleProxyBuilder``: each object's elements in a compound of its own."""

    def __init__(self) -> None:
        super().__init__()
        #: Of each product, the compound that stands for each object shown.
        self.fProductMap: dict[int, dict[int, REveCollectionCompound]] = {}

    def BuildItem(self, data: Any, number: int, holder: Any, context: Any) -> None:
        raise RuntimeError("virtual Build(const T&, int, REveElement&, const REveViewContext*) "
                           "not implemented by inherited class.")

    def BuildItemViewType(self, data: Any, number: int, holder: Any, kind: Any,
                          context: Any) -> None:  # fmt: skip
        raise RuntimeError("virtual BuildViewType(const T&, int, REveElement&, const "
                           "REveViewContext*) not implemented by inherited class.")

    def CreateCompound(self, color: Any = True, spread: Any = False) -> REveCollectionCompound:
        """``CreateCompound``: a compound as the objects' are: pickable, in the collection's
        colour, which its children take where they had the one before, or all do."""
        made = REveCollectionCompound(self.m_collection)
        made.CSCImplySelectAllChildren()
        made.SetPickable(True)
        if color:
            made.SetMainColor(self.m_collection.GetMainColor())
            made.SetMainTransparency(self.m_collection.GetMainTransparency())
        if spread:
            made.CSCApplyMainColorToAllChildren()
            made.CSCApplyMainTransparencyToAllChildren()
        else:
            made.CSCApplyMainColorToMatchingChildren()
            made.CSCApplyMainTransparencyToMatchingChildren()
        return made

    def GetHolder(self, product: Any, number: int) -> REveCollectionCompound:
        """``GetHolder``: the compound for an object: its own, one no object has now, or new."""
        held = self.fProductMap.setdefault(id(product), {})
        if number in held:
            return held[number]
        holder = next((c for c in product.RefChildren() if not c.fUsed), None)
        if holder is None:
            holder = self.CreateCompound(True, True)
            self._taken(holder, product, number)
            product.AddElement(holder)
        else:
            self._taken(holder, product, number)
        return holder

    def _taken(self, holder: REveCollectionCompound, product: Any, number: int) -> None:
        """Have ``holder`` stand for an object, under its name."""
        holder.fUsed, holder.fNumber = True, number
        holder.SetName(f"{self.m_collection.GetName()} {number}")
        self.fProductMap[id(product)][number] = holder

    def _items(self, collection: Any, product: Any) -> Any:
        """Each object shown: what it is, its number, and the compound for it."""
        for number in range(collection.GetNItems()):
            if collection.GetDataItem(number).GetVisible():
                yield collection.GetDataPtr(number), number, self.GetHolder(product, number)

    def BuildProduct(self, collection: Any, product: Any, context: Any) -> None:
        for data, number, holder in self._items(collection, product):
            self.BuildItem(data, number, holder, context)

    def BuildProductViewType(self, collection: Any, product: Any, kind: Any, context: Any) -> None:
        for data, number, holder in self._items(collection, product):
            self.BuildItemViewType(data, number, holder, kind, context)

    def VisibilityModelChanges(self, number: int, elements: Any, kind: Any, context: Any) -> bool:
        """``VisibilityModelChanges``: build an object not built until now, if it is shown."""
        if not self.m_collection.GetDataItem(number).GetVisible():
            return False
        holder, data = self.GetHolder(elements, number), self.m_collection.GetDataPtr(number)
        if self.HaveSingleProduct():
            self.BuildItem(data, number, holder, context)
        else:
            self.BuildItemViewType(data, number, holder, kind, context)
        return True

    def ModelChanges(self, numbers: Any, product: Any = None) -> None:
        held = self.fProductMap.setdefault(id(product.m_elements), {})
        for number in map(int, numbers):
            if number in held:
                self._changed(held[number], number, product.m_viewContext)
            elif self.VisibilityModelChanges(number, product.m_elements, product.m_viewType,
                                             product.m_viewContext):  # fmt: skip
                _projected(product.m_elements, held[number])

    def _changed(self, holder: Any, number: int, context: Any) -> None:
        item = self.m_collection.GetDataItem(number)
        holder.SetRnrState(item.GetVisible())
        holder.SetMainColor(item.GetMainColor())
        self.LocalModelChanges(number, holder, context)

    def FillImpliedSelected(self, implied: Any, numbers: Any, product: Any = None) -> None:
        held = self.fProductMap.get(id(product.m_elements), {})
        for number in sorted(map(int, numbers)):
            if number in held:
                held[number].FillImpliedSelectedSet(implied, numbers)

    def Clean(self) -> None:
        """``Clean``: the objects' elements go; the compounds stay, for the next objects."""
        for product in self.m_products:
            self.fProductMap[id(product.m_elements)] = {}
            for holder in product.m_elements.RefChildren():
                holder.fUsed = False
                holder.DestroyElements()
        self.CleanLocal()


class _OfKind(type):
    """``REveDataSimpleProxyBuilderTemplate<T>``, which is the same builder whatever ``T`` is."""

    def __getitem__(cls, kind: Any) -> type:
        return cls


class REveDataSimpleProxyBuilderTemplate(REveDataSimpleProxyBuilder, metaclass=_OfKind):
    """``REveDataSimpleProxyBuilderTemplate<T>``: one told each object as the ``T`` it is."""


class REveTableProxyBuilder(REveDataProxyBuilderBase):
    """``REveTableProxyBuilder``: the collection as a table, while it is the one on show."""

    def __init__(self) -> None:
        super().__init__()
        self.fTable: REveDataTable | None = None

    def WillHandleInteraction(self) -> bool:
        return True

    def Build(self) -> None:
        """``Build``: make the table, or its columns again where what is shown has changed."""
        if not self.m_products:
            return
        info = self.m_products[0].m_viewContext.GetTableViewInfo()
        if info.GetDisplayedCollection() != self.m_collection.GetElementId():
            return
        if self.fTable is None:
            self.fTable = REveDataTable("ProxyTable")
            self.fTable.SetCollection(self.m_collection)
            self.m_products[0].m_elements.AddElement(self.fTable)
            self._columns(info)
        elif info.GetConfigChanged():
            self.fTable.DestroyElements()
            self._columns(info)
        self.fTable.StampObjProps()

    def _columns(self, info: Any) -> None:
        assert self.fTable is not None
        for entry in info.RefTableEntries(self.m_collection.GetItemClass().GetName()):
            column = REveDataColumn(entry.fName)
            self.fTable.AddElement(column)
            column.SetPrecision(entry.fPrecision)
            column.SetExpressionAndType(entry.fExpression, entry.fType)
            column.compiled()

    def ConfigChanged(self) -> None:
        self.Build()

    def ModelChanges(self, numbers: Any, product: Any = None) -> None:
        if self.fTable is not None:
            self.fTable.StampObjProps()

    def Clean(self) -> None:
        """``Clean``: nothing: a table is changed, and not made again."""
