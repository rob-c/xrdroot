"""``TNeuron`` and ``TSynapse``: the units ROOT's multilayer perceptron is built from.

A synapse carries one neuron's output to the next, scaled by its weight; a neuron sums
what its incoming synapses bring, adds its own bias weight, and applies its activation.
Training is back-propagation: a neuron's ``GetDeDw`` is the derivative of the error with
respect to its own input, a synapse's is its pre-neuron's output times its post-neuron's.
The values are buffered - ``SetNewEvent`` says the buffers are stale - because one entry
is asked for a neuron's value many times as the backward pass walks the graph.
"""

from __future__ import annotations

import math
from enum import IntEnum
from typing import Any

import numpy as np

from ...errors import UnsupportedFeatureError
from ..core.objects import TNamed, TObject

__all__ = ["ENeuronType", "TNeuron", "TSynapse"]

#: The refusal a layout naming an array branch meets: ROOT expands a fixed-size array into
#: one neuron per element, which needs the elements' count from the tree rather than here.
ARRAY_BRANCH = (
    "a network built from an array branch, whose elements ROOT expands into one neuron "
    "each; name one element per neuron in the layout instead, as in \"x[0],x[1]:5:y\""
)


class ENeuronType(IntEnum):
    """``TNeuron::ENeuronType``: how a neuron makes its output from its input.

    ``kSoftmax`` needs its whole layer, which is what ``AddInLayer`` tells it about.
    """

    kOff = 0
    kLinear = 1
    kSigmoid = 2
    kTanh = 3
    kGauss = 4
    kSoftmax = 5
    kExternal = 6


def _refuse_arrays() -> None:
    """Refuse an array branch, naming the spelling that does work."""
    raise UnsupportedFeatureError(ARRAY_BRANCH)


class TNeuron(TNamed):
    """``TNeuron``: one unit of a multilayer perceptron.

    Its value is the activation of its weighted input, which is its bias weight plus every
    incoming synapse's contribution. An input neuron has no incoming synapse and its value
    is the branch it reads, normalised.

    ROOT's sigmoid is tabulated: an eighth-order polynomial through the logistic
    tabulated every 0.1 from -35 to +35, giving the same number to about fifteen digits.
    This evaluates the logistic itself - what that table approximates - with the same
    saturation at both ends: ``exp(x)`` below -35 and 1 above +35. The derivative is
    ROOT's formula exactly, including its ``exp(-|x|)`` past |x| = 5, which is what the
    training follows.
    """

    CLASS_TITLE = "Neuron for MultiLayerPerceptrons"

    kOff = ENeuronType.kOff
    kLinear = ENeuronType.kLinear
    kSigmoid = ENeuronType.kSigmoid
    kTanh = ENeuronType.kTanh
    kGauss = ENeuronType.kGauss
    kSoftmax = ENeuronType.kSoftmax
    kExternal = ENeuronType.kExternal

    def __init__(
        self,
        type: Any = ENeuronType.kSigmoid,
        name: Any = "",
        title: Any = "",
        extF: Any = "",
        extD: Any = "",
    ) -> None:
        super().__init__(str(name), str(title))
        #: The synapses that bring this neuron what it sums, and those it hands on to.
        self._pre: list[TSynapse] = []
        self._post: list[TSynapse] = []
        #: The neurons of this neuron's own layer, which a softmax normalises over.
        self._layer: list[TNeuron] = []
        self._weight = 0.0
        #: ``fNorm``: the RMS and the mean a branch is normalised by, in ROOT's order.
        self._norm = [1.0, 0.0]
        self._type = ENeuronType(int(type))
        #: The two formulas of an external neuron, which only that type has.
        self._ext_f: Any = self._external(extF) if self._type == ENeuronType.kExternal else None
        self._ext_d: Any = self._external(extD) if self._type == ENeuronType.kExternal else None
        #: Every entry's value of the branch this reads, and which entry is current: the
        #: network sets the row, as ROOT's ``TTree::GetEntry`` sets the tree's.
        self._values: Any = None
        self._row: list[int] = [0]
        self._index = 0
        self._new_input = True
        self._new_value = True
        self._new_deriv = True
        self._new_dedw = True
        self._input = 0.0
        self._value = 0.0
        self._derivative = 0.0
        self._dedw = 0.0
        self._total_dedw = 0.0

    def _external(self, text: Any) -> Any:
        """The formula an external neuron's activation or derivative is."""
        from ..core.troot import gROOT

        found = gROOT.FindObject(str(text)) if str(text) else None
        if found is None or not hasattr(found, "Eval"):
            raise UnsupportedFeatureError(
                "an external neuron, whose activation is a TFormula the session holds: the "
                f"formula {text!r} is not in gROOT's list of functions; make it first, or "
                "give the network a built-in neuron type"
            )
        return found

    # -- the graph ------------------------------------------------------------------

    def GetPre(self, n: Any) -> TSynapse | None:
        """The nth synapse into this neuron, as ``TObjArray::At`` gives it."""
        return self._pre[int(n)] if 0 <= int(n) < len(self._pre) else None

    def GetPost(self, n: Any) -> TSynapse | None:
        """The nth synapse out of this neuron."""
        return self._post[int(n)] if 0 <= int(n) < len(self._post) else None

    def GetInLayer(self, n: Any) -> TNeuron | None:
        """The nth neuron of this neuron's layer, itself included."""
        return self._layer[int(n)] if 0 <= int(n) < len(self._layer) else None

    def AddInLayer(self, nearP: TNeuron) -> None:
        """Tell this neuron about one more neuron of its layer, for a softmax."""
        self._layer.append(nearP)

    def AddPre(self, pre: TSynapse) -> None:
        """Take one more synapse in, which ``TSynapse`` does when it is made."""
        self._pre.append(pre)

    def AddPost(self, post: TSynapse) -> None:
        """Hand one more synapse on, which ``TSynapse`` does when it is made."""
        self._post.append(post)

    def GetType(self) -> ENeuronType:
        """``GetType``: this neuron's activation."""
        return self._type

    # -- the branch -----------------------------------------------------------------

    def UseBranch(self, tree: Any, formula: Any) -> Any:
        """Read a branch of ``tree``, over all its entries, normalising what it gives.

        The normalisation is ROOT's: the mean and the RMS of the values over every entry of
        the tree, which is what ROOT reads off the one-bin histogram its ``Draw`` fills. A
        branch with no spread is divided by one, so a constant input stays constant rather
        than becoming an infinity. The last statement of a formula - ``x{2}`` - names the
        element of an array, in ROOT's spelling, and is not part of the formula.
        """
        from ..trees.formula import TTreeFormula

        text, index = _split_index(str(formula))
        self._values = self._read(tree, text)
        self._index = index
        self._norm = _normalisation(self._values)
        return TTreeFormula(f"NF{id(self)}", text, tree)

    def _read(self, tree: Any, text: str) -> Any:
        """Every entry's value of one formula, as ``TTree::Draw`` of it would read them."""
        backing = tree._backing()
        found = backing.arrays([text])[text]
        if not isinstance(found, np.ndarray):
            _refuse_arrays()
        return np.asarray(found, dtype=np.float64)

    def GetBranch(self) -> float:
        """The current entry's value of the branch, with ROOT's ``nan`` read as zero."""
        if self._values is None:
            return 0.0
        value = float(self._values[self._row[0]])
        return 0.0 if math.isnan(value) else value

    def SetNormalisation(self, mean: Any, RMS: Any) -> None:
        """Divide by ``RMS`` and subtract ``mean``, as ROOT's ``SetNormalisation`` does."""
        self._norm = [float(RMS), float(mean)]

    def GetNormalisation(self) -> list[float]:
        """The RMS and the mean this neuron normalises by, in ROOT's order."""
        return self._norm

    # -- the values -----------------------------------------------------------------

    def SetNewEvent(self) -> None:
        """Say the buffered values are stale, as a new entry makes them."""
        self._new_input = True
        self._new_value = True
        self._new_deriv = True
        self._new_dedw = True

    def _summed_input(self) -> float:
        """The bias weight plus every incoming synapse's contribution, in ROOT's order.

        A neuron with no incoming synapse sums nothing at all, as ROOT's ``GetInput``
        does - an input neuron's value is its branch, never this.
        """
        total = 0.0
        if self._pre:
            total = self._weight
            for synapse in self._pre:
                total += synapse.GetValue()
        return total

    def GetInput(self) -> float:
        """What this neuron sums, buffered until the next entry."""
        if self._new_input:
            self._new_input = False
            self._input = self._summed_input()
        return self._input

    def GetValue(self) -> float:
        """This neuron's output: its activation of its input, or its branch normalised."""
        if not self._new_value:
            return self._value
        self._new_value = False
        if not self._pre:
            self._value = (self.GetBranch() - self._norm[1]) / self._norm[0]
        else:
            self._value = self._activated(self.GetInput())
        return self._value

    def _activated(self, input: float) -> float:
        """The activation of one input, by this neuron's type."""
        if self._type == ENeuronType.kOff:
            return 0.0
        if self._type == ENeuronType.kLinear:
            return input
        if self._type == ENeuronType.kSigmoid:
            return self.Sigmoid(input)
        if self._type == ENeuronType.kTanh:
            return math.tanh(input)
        if self._type == ENeuronType.kGauss:
            return math.exp(-input * input)
        if self._type == ENeuronType.kSoftmax:
            return self._softmax(input)
        return float(self._ext_f.Eval(input))

    def _softmax(self, input: float) -> float:
        """This neuron's share of its layer's exponentials, or an even share of none."""
        total = 0.0
        for mate in self._layer:
            total += math.exp(mate.GetInput())
        if total > 0.0:
            return math.exp(input) / total
        return 1.0 / len(self._layer)

    def GetDerivative(self) -> float:
        """The derivative of the activation at the working point, buffered."""
        if not self._new_deriv:
            return self._derivative
        self._new_deriv = False
        self._derivative = self._slope(self._summed_input())
        return self._derivative

    def _slope(self, input: float) -> float:
        """The activation's derivative at one input, by this neuron's type."""
        if self._type == ENeuronType.kOff:
            return 0.0
        if self._type == ENeuronType.kLinear:
            return 1.0
        if self._type == ENeuronType.kSigmoid:
            return self.DSigmoid(input)
        if self._type == ENeuronType.kTanh:
            return 1 - math.tanh(input) * math.tanh(input)
        if self._type == ENeuronType.kGauss:
            return -2 * input * math.exp(-input * input)
        if self._type == ENeuronType.kSoftmax:
            # Not the derivative: a softmax's own is the whole layer's, which GetDeDw
            # corrects for. ROOT hands back the value here and lets that method do it.
            return self.GetValue()
        return float(self._ext_d.Eval(input))

    def Sigmoid(self, x: float) -> float:
        """The logistic, which ROOT's tabulated sigmoid is a fit to; see the class."""
        if x < -709.0:
            return math.exp(x)
        return 1.0 / (1.0 + math.exp(-x))

    def DSigmoid(self, x: float) -> float:
        """ROOT's derivative of the sigmoid: ``exp(-|x|)`` past |x| = 5, else ``e/(1+e)^2``."""
        if abs(x) > 5:
            return math.exp(-abs(x))
        expmx = math.exp(-x)
        return expmx / ((1 + expmx) * (1 + expmx))

    def ForceExternalValue(self, value: Any) -> None:
        """Set the value as though the branch held ``value``, which ``Evaluate`` uses."""
        self._new_value = False
        self._value = (float(value) - self._norm[1]) / self._norm[0]

    def GetError(self) -> float:
        """The output neuron's error - its output less its target - and 0 for the rest."""
        if self._post:
            return 0.0
        return self.GetValue() - (self.GetBranch() - self._norm[1]) / self._norm[0]

    def GetTarget(self) -> float:
        """The target an output neuron is trained towards, normalised, and 0 for the rest."""
        if self._post:
            return 0.0
        return (self.GetBranch() - self._norm[1]) / self._norm[0]

    def GetDeDw(self) -> float:
        """The derivative of the error with respect to this neuron's input, buffered.

        An output neuron's is its error - which is why a linear output goes with the
        sum-of-squares error, a sigmoid one with the binary cross-entropy and a softmax
        one with 1-of-c cross-entropy. A hidden neuron's is its post-synapses' weighted
        derivatives, times its own activation's slope; a softmax hidden neuron corrects
        the weight by its input first, as ROOT does.
        """
        if not self._new_dedw:
            return self._dedw
        self._new_dedw = False
        if not self._post:
            self._dedw = self.GetError()
        else:
            self._dedw = self._forwarded_derivative() * self.GetDerivative()
        return self._dedw

    def _forwarded_derivative(self) -> float:
        """The sum over the post-synapses of the error's derivative past this neuron."""
        total = 0.0
        for synapse in self._post:
            post = synapse.GetPost()
            if post is None:
                continue
            after = post.GetDeDw()
            if self._type == ENeuronType.kSoftmax:
                total += (synapse.GetWeight() - post.GetInput()) * after
            else:
                total += synapse.GetWeight() * after
        return total

    # -- the weights ----------------------------------------------------------------

    def SetWeight(self, w: Any) -> None:
        """Set the bias weight of the linear combination this neuron makes."""
        self._weight = float(w)

    def GetWeight(self) -> float:
        """This neuron's bias weight."""
        return self._weight

    def SetDEDw(self, in_: Any) -> None:
        """Set the sum over the training sample of ``GetDeDw``, which a pass computes."""
        self._total_dedw = float(in_)

    def GetDEDw(self) -> float:
        """The summed ``GetDeDw`` of the last pass over the training sample."""
        return self._total_dedw


def _split_index(formula: str) -> tuple[str, int]:
    """A formula and the array element its trailing ``{n}`` names, which ROOT splits off."""
    if formula.endswith("}") and "{" in formula:
        head, _, tail = formula.rpartition("{")
        if tail[:-1].isdigit():
            return head, int(tail[:-1])
    return formula, 0


def _normalisation(values: Any) -> list[float]:
    """ROOT's ``fNorm`` for a branch: its RMS and its mean, in that order.

    ROOT reads them off the one-bin histogram ``TTree::Draw`` fills, which accumulates in
    the entries' own order - so this sums the same way, and a branch with no spread is
    divided by one.
    """
    count = len(values)
    if not count:
        return [1.0, 0.0]
    mean = float(sum(values)) / count
    square = float(sum(value * value for value in values)) / count
    rms = math.sqrt(max(square - mean * mean, 0.0))
    return [1.0 if rms < 1e-15 else rms, mean]


class TSynapse(TObject):
    """``TSynapse``: a weighted connection from one neuron to the next.

    ROOT's synapse is its two neurons, its weight, and the error's derivative with respect
    to that weight. It registers itself with both neurons as it is made, which is what
    makes the graph traversable in both directions.
    """

    CLASS_TITLE = "simple weighted bidirectional connection between 2 neurons"

    def __init__(self, pre: TNeuron | None = None, post: TNeuron | None = None,
                 w: Any = 1.0) -> None:
        super().__init__()
        self._pre = pre
        self._post = post
        self._weight = float(w)
        self._total_dedw = 0.0
        if pre is not None:
            pre.AddPost(self)
        if post is not None:
            post.AddPre(self)

    def SetPre(self, pre: TNeuron) -> None:
        """Set the neuron before this synapse, once."""
        if self._pre is not None:
            from ..core.messages import Error

            Error("SetPre", "this synapse is already assigned to a pre-neuron.")
            return
        self._pre = pre
        pre.AddPost(self)

    def SetPost(self, post: TNeuron) -> None:
        """Set the neuron after this synapse, once."""
        if self._post is not None:
            from ..core.messages import Error

            Error("SetPost", "this synapse is already assigned to a post-neuron.")
            return
        self._post = post
        post.AddPre(self)

    def GetPre(self) -> TNeuron | None:
        """The neuron before this synapse."""
        return self._pre

    def GetPost(self) -> TNeuron | None:
        """The neuron after this synapse."""
        return self._post

    def SetWeight(self, w: Any) -> None:
        """Set the factor this synapse multiplies the pre-neuron's output by."""
        self._weight = float(w)

    def GetWeight(self) -> float:
        """That factor."""
        return self._weight

    def GetValue(self) -> float:
        """What this synapse brings the post-neuron: the pre-neuron's output, weighted."""
        return 0.0 if self._pre is None else self._weight * self._pre.GetValue()

    def GetDeDw(self) -> float:
        """The derivative of the error with respect to this synapse's weight."""
        if self._pre is None or self._post is None:
            return 0.0
        return self._pre.GetValue() * self._post.GetDeDw()

    def SetDEDw(self, in_: Any) -> None:
        """Set the sum over the training sample of ``GetDeDw``, which a pass computes."""
        self._total_dedw = float(in_)

    def GetDEDw(self) -> float:
        """The summed ``GetDeDw`` of the last pass over the training sample."""
        return self._total_dedw
