"""``TMultiLayerPerceptron``: ROOT's feed-forward network, trained on a tree.

The network is described by one string, layers separated by colons: the input neurons by
the expressions that feed them, the hidden layers by how many neurons they have, and the
output neurons by the expressions they learn - ``"x,y:10:5:f"``. An expression beginning
with ``@`` is normalised to mean 0 and RMS 1 over the tree; one ending with ``!`` makes
the output layer a set of softmaxes. Training reads a sample of the tree's entries - all
of them, or those an entry list or a cut names - and a test sample it never learns from.

Every learning method is here: ``kStochastic`` and ``kBatch`` go down the gradient with a
step of ``eta``, and ``kSteepestDescent``, ``kRibierePolak``, ``kFletcherReeves`` and
``kBFGS`` - the default - search along a direction with a parabolic line search. The
arithmetic follows ROOT's ``math/mlp/src/TMultiLayerPerceptron.cxx`` operation for
operation, so a network whose weights were set the same way trains the same way: the
epochs print the same errors to the last digit any of ROOT's own runs would.

Two things are ROOT's and are kept on purpose. The weight randomisation is seeded from the
clock (``TRandom3(TTimeStamp().GetSec())``), so no run of ROOT repeats another's either;
``Randomize(seed)`` is an addition that fixes the seed, for a test that needs one. And a
weight dump writes ROOT's three comment lines and one number per line, but with enough
digits to be read back exactly, where ROOT's own dump keeps six.
"""

from __future__ import annotations

import math
import re
import sys
import time
from enum import IntEnum
from typing import Any, NamedTuple

import numpy as np

from ...errors import UnsupportedFeatureError
from ..core.messages import Error, Info
from ..core.objects import TObject
from .neurons import ENeuronType, TNeuron, TSynapse

__all__ = ["EDataSet", "ELearningMethod", "TMultiLayerPerceptron"]

#: ``DBL_EPSILON`` and ``DBL_MAX``, which ROOT's cross-entropy errors compare against.
EPSILON = sys.float_info.epsilon
LARGEST = sys.float_info.max

#: How ``update=`` is spelled in ``Train``'s options, whose digits say how often to print.
UPDATE = re.compile(r"update=[0-9]*")

#: How many significant digits a number is written with here: enough to read it back.
DIGITS = 17

#: The one line every FORTRAN function of an export begins with, as ROOT writes it.
IMPLICIT = "      implicit double precision (a-h,n-z)\n"


class ELearningMethod(IntEnum):
    """``TMultiLayerPerceptron::ELearningMethod``: how the weights move each epoch."""

    kStochastic = 0
    kBatch = 1
    kSteepestDescent = 2
    kRibierePolak = 3
    kFletcherReeves = 4
    kBFGS = 5


class EDataSet(IntEnum):
    """``TMultiLayerPerceptron::EDataSet``: the sample an error or a result is of."""

    kTraining = 0
    kTest = 1


class _Options(NamedTuple):
    """What ``Train``'s option string asked for, decoded as ROOT decodes it."""

    verbosity: int
    stepping: int
    new_canvas: bool
    min_train: bool
    min_test: bool


class _Values(NamedTuple):
    """Where the training and test entries come from in the constructor's arguments."""

    layout: str
    weight: Any
    data: Any
    training: Any
    test: Any
    type: Any
    ext_f: Any
    ext_d: Any


def _atoi(text: str) -> int:
    """``atoi``: the integer a string starts with, and 0 when it starts with no digits."""
    found = re.match(r"\s*([+-]?[0-9]+)", text)
    return int(found.group(1)) if found else 0


def _number(value: float) -> str:
    """A number as ``std::cout`` writes one: six significant digits, ``%g``'s way."""
    return f"{value:g}"


def _untyped(value: Any) -> Any:
    """A value as the checker knows nothing about it: an object whose setters are made at
    import time, on an attribute mixin, and so are not in its type."""
    return value


def _where(method: str) -> str:
    """Where a message says it came from: ROOT's ``TObject`` prefixes the class's name.

    ROOT's own source names the class in a few places as well, and its messages then read
    ``TMultiLayerPerceptron::TMultiLayerPerceptron::Train()``; these keep that, because
    what a script sees is what ROOT printed.
    """
    return f"TMultiLayerPerceptron::{method}"


def _tokens(text: str) -> list[str]:
    """A layer's expressions, split as ``TString::Tokenize(", ")`` splits them."""
    return [token for token in re.split(r"[, ]+", text) if token]


def _first(text: str) -> int:
    """Where the first colon is, which separates the input layer from the rest."""
    return text.find(":")


def _input_of(structure: str) -> str:
    """The input layer's part of a layout string."""
    return structure[:_first(structure)]


def _hidden_of(structure: str) -> str:
    """The hidden layers' part: between the first colon and the last."""
    return structure[_first(structure) + 1 : structure.rfind(":")]


def _output_of(structure: str) -> str:
    """The output layer's part: after the last colon."""
    return structure[structure.rfind(":") + 1 :]


def _hidden_sizes(hidden: str) -> list[int]:
    """How many neurons each hidden layer has, in order."""
    return [_atoi(piece) for piece in hidden.split(":")] if hidden else []


def _values(layout: Any, rest: tuple[Any, ...], named: dict[str, Any]) -> _Values:
    """The constructor's arguments, by the position ROOT's four signatures give them.

    A weight is a string and a data set is a tree, so the second argument says which of the
    two overloads it belongs to; the rest are in one order in all of them.
    """
    items = list(rest)
    weight, data = _weight_and_data(items, named)
    given = _training_and_type(items, named)
    ext_f = named.get("extF", items.pop(0) if items else "")
    ext_d = named.get("extD", items.pop(0) if items else "")
    return _Values(
        str(layout), weight, data, given["training"], given["test"], given["type"], ext_f, ext_d
    )


def _weight_and_data(items: list[Any], named: dict[str, Any]) -> tuple[Any, Any]:
    """The weight expression and the tree, taken off the front of the arguments."""
    weight = named.get("weight")
    data = named.get("data")
    if items and isinstance(items[0], str) and weight is None and not _is_tree(items[0]):
        weight = items.pop(0)
    if items and data is None and _is_tree(items[0]):
        data = items.pop(0)
    return weight, data


def _training_and_type(items: list[Any], named: dict[str, Any]) -> dict[str, Any]:
    """The two sample selections and the hidden neurons' type, by position."""
    given = {name: named.get(name) for name in ("training", "test", "type")}
    for name, value in given.items():
        if items and value is None:
            given[name] = items.pop(0)
    return given


def _is_tree(value: Any) -> bool:
    """Is this one of ROOT's trees, rather than a cut, a weight or an entry list?"""
    return hasattr(value, "GetEntries") and hasattr(value, "GetEntry")


def _options(option: str) -> _Options:
    """``Train``'s options, decoded as ROOT decodes them."""
    verbosity = (1 if "text" in option else 0) + (2 if "graph" in option else 0)
    stepping = 1
    if "update=" in option:
        # ROOT divides by this, so an ``update=`` with no digits would stop its training
        # with a floating-point exception; every epoch is printed here instead.
        setting = UPDATE.search(option)
        stepping = _atoi(setting.group(0)[7:]) if setting else 1
        stepping = stepping or 1
    return _Options(
        verbosity,
        stepping,
        "current" not in option,
        "minerrortrain" in option,
        "minerrortest" in option,
    )


def _small_enough(choices: _Options, minE: float, training_e: float, test_e: float) -> bool:
    """Has either sample's error fallen below the one ``Train`` was told to stop at?"""
    return (choices.min_train and training_e <= minE) or (choices.min_test and test_e <= minE)


def _entries(selection: Any, tree: Any) -> np.ndarray[Any, Any] | None:
    """The entries a training or test selection keeps, as ROOT's ``TEventList`` holds them.

    A cut is ROOT's ``TTree::Draw(">>list", cut)``, which is every entry whose expression is
    not zero; no cut at all keeps every entry of the tree. Anything with ``GetN`` and
    ``GetEntry`` is an event list and is read as one.
    """
    if selection is None:
        return None
    if isinstance(selection, str):
        return _kept_by(tree, selection)
    if hasattr(selection, "GetN") and hasattr(selection, "GetEntry"):
        return np.array([int(selection.GetEntry(i)) for i in range(int(selection.GetN()))],
                        dtype=np.int64)
    return np.asarray(selection, dtype=np.int64)


def _kept_by(tree: Any, cut: str) -> np.ndarray[Any, Any]:
    """The entries of ``tree`` a cut keeps, in order."""
    count = int(tree.GetEntries())
    if not cut.strip():
        return np.arange(count, dtype=np.int64)
    kept = tree._backing().arrays(["Entry$"], cut=cut)["Entry$"]
    return np.asarray(kept, dtype=np.int64)


def _column(tree: Any, formula: str) -> np.ndarray[Any, Any]:
    """Every entry's value of one formula, as ``TTree::Draw`` of it would read them."""
    found = tree._backing().arrays([formula])[formula]
    if not isinstance(found, np.ndarray):
        raise UnsupportedFeatureError(
            f"every entry of {formula!r} as one number each, which an array branch does not "
            "give: name one element per neuron in the layout instead, as in \"x[0],x[1]:5:y\""
        )
    return np.asarray(found, dtype=np.float64)


class _Plot:
    """The training curves ``Train``'s ``graph`` option draws, and the canvas they are on."""

    def __init__(self, epochs: int, new_canvas: bool) -> None:
        from ..core.graphs import TGraph
        from ..core.stacks import TMultiGraph
        from ..graphics.canvas import TCanvas
        from ..graphics.legend import TLegend
        from ..graphics.pads import gPad

        self._legend = TLegend
        canvas = TCanvas("NNtraining", "Neural Net training") if new_canvas else gPad
        self.canvas = canvas if canvas is not None else TCanvas("NNtraining", "Neural Net training")
        self.canvas.SetLeftMargin(0.14)
        # The curves' setters come from TAttLine's mixin, made when it is defined, so a
        # type checker cannot see them on a graph: ROOT's own drawing sets them here.
        self.train = _untyped(TGraph(epochs))
        self.test = _untyped(TGraph(epochs))
        self.train.SetLineColor(4)
        self.test.SetLineColor(2)
        self.graph = TMultiGraph()
        self.graph.Add(self.train)
        self.graph.Add(self.test)
        self.graph.Draw("LA")
        # A drawn multigraph has made its axes, so these are the two ROOT titles them with.
        # ROOT also asks for the labels to be written with decimals; xrdroot's axes carry
        # no such flag, so there is nothing here to ask.
        self.graph.GetXaxis().SetTitle("Epoch")
        self.graph.GetYaxis().SetTitle("Error")

    def point(self, epoch: int, training: float, test: float, epochs: int) -> None:
        """Record one epoch's two errors, and the first one over the whole range."""
        self.train.SetPoint(epoch, epoch, training)
        self.test.SetPoint(epoch, epoch, test)
        if not epoch:
            for later in range(1, epochs):
                self.train.SetPoint(later, later, training)
                self.test.SetPoint(later, later, test)

    def update(self) -> None:
        """Redraw, unzooming the axis as ROOT does so every point stays visible."""
        axis = self.graph.GetYaxis()
        axis.UnZoom()
        axis.SetTitleOffset(1.4)
        self.canvas.Modified()
        self.canvas.Update()

    def finish(self) -> None:
        """Label the two curves."""
        legend = self._legend(0.75, 0.80, 0.95, 0.95)
        legend.AddEntry(self.graph.GetListOfGraphs().At(0), "Training sample", "L")
        legend.AddEntry(self.graph.GetListOfGraphs().At(1), "Test sample", "L")
        legend.Draw()


class TMultiLayerPerceptron(TObject):
    """``TMultiLayerPerceptron``: see the module's docstring."""

    CLASS_TITLE = "a Neural Network"

    #: ROOT's own spellings of the six methods and the two samples. The two enumerations
    #: themselves are the module's, as ``ENeuronType`` is: naming them here would shadow
    #: them for every method of this class that annotates a parameter with one.
    kStochastic = ELearningMethod.kStochastic
    kBatch = ELearningMethod.kBatch
    kSteepestDescent = ELearningMethod.kSteepestDescent
    kRibierePolak = ELearningMethod.kRibierePolak
    kFletcherReeves = ELearningMethod.kFletcherReeves
    kBFGS = ELearningMethod.kBFGS
    kTraining = EDataSet.kTraining
    kTest = EDataSet.kTest

    def __init__(self, layout: Any = "", *rest: Any, **named: Any) -> None:
        super().__init__()
        given = _values(layout, rest, named)
        self._data: Any = None
        self._network: list[TNeuron] = []
        self._first_layer: list[TNeuron] = []
        self._last_layer: list[TNeuron] = []
        self._synapses: list[TSynapse] = []
        self._structure = given.layout
        self._weight = "1" if given.weight is None else str(given.weight)
        self._type = ENeuronType.kSigmoid if given.type is None else ENeuronType(int(given.type))
        self._out_type = ENeuronType.kLinear
        self._ext_f, self._ext_d = given.ext_f, given.ext_d
        self._training: np.ndarray[Any, Any] | None = None
        self._test: np.ndarray[Any, Any] | None = None
        self._method = ELearningMethod.kBFGS
        self._eta = 0.1
        self._epsilon = 0.0
        self._delta = 0.0
        self._eta_decay = 1.0
        self._tau = 3.0
        self._reset = 50
        self._last_alpha = 0.0
        #: Which entry of the tree the neurons read, and the tree's own weight per entry.
        self._row = [0]
        self._weights: np.ndarray[Any, Any] | None = None
        self._tree_weight = 1.0
        self._current_tree = -1
        self._attached = 0
        #: The training's own state: the step, the direction and the BFGS matrices.
        self._buffer: list[float] = []
        self._direction: list[float] = []
        self._bfgsh = np.zeros((1, 1))
        self._gamma = np.zeros((1, 1))
        self._delta_matrix = np.zeros((1, 1))
        self._seed: int | None = None
        if given.data is not None:
            self._data = given.data
            self._build()
            self.SetTrainingDataSet(given.training)
            self.SetTestDataSet(given.test)
            self._attach_data()
        elif str(layout):
            self._data = None

    # -- what ROOT asks about ---------------------------------------------------------

    def GetStructure(self) -> str:
        """The layout string the network was built from, its inputs expanded."""
        return self._structure

    def GetType(self) -> ENeuronType:
        """The activation of the hidden neurons."""
        return self._type

    def GetLearningMethod(self) -> ELearningMethod:
        """How the weights move each epoch."""
        return self._method

    def GetEta(self) -> float:
        """``eta``, the step of the two gradient methods, after any decay."""
        return self._eta

    def GetEpsilon(self) -> float:
        """How much of the previous step the gradient methods keep."""
        return self._epsilon

    def GetDelta(self) -> float:
        """What is added to every derivative, as ROOT adds it."""
        return self._delta

    def GetEtaDecay(self) -> float:
        """What ``eta`` is multiplied by each epoch."""
        return self._eta_decay

    def GetTau(self) -> float:
        """How far the line search stretches its interval each try."""
        return self._tau

    def GetReset(self) -> int:
        """How many epochs pass before the direction is the steepest descent again."""
        return self._reset

    def SetEta(self, eta: Any) -> None:
        """Set the gradient methods' step."""
        self._eta = float(eta)

    def SetEpsilon(self, eps: Any) -> None:
        """Set how much of the previous step the gradient methods keep."""
        self._epsilon = float(eps)

    def SetDelta(self, delta: Any) -> None:
        """Set what is added to every derivative."""
        self._delta = float(delta)

    def SetEtaDecay(self, ed: Any) -> None:
        """Set what ``eta`` is multiplied by each epoch."""
        self._eta_decay = float(ed)

    def SetTau(self, tau: Any) -> None:
        """Set how far the line search stretches its interval each try."""
        self._tau = float(tau)

    def SetReset(self, reset: Any) -> None:
        """Set how many epochs pass before the direction resets to the steepest descent."""
        self._reset = int(reset)

    def SetLearningMethod(self, method: Any) -> None:
        """Choose how the weights move each epoch."""
        self._method = ELearningMethod(int(method))

    # -- the data ---------------------------------------------------------------------

    def SetData(self, data: Any) -> None:
        """Train on this tree, which ROOT refuses to replace once one is set."""
        if self._data is not None:
            print("Error: data already defined.", file=sys.stderr)
            return
        self._data = data
        if data is not None:
            self._build()
            self._attach_data()

    def SetEventWeight(self, branch: Any) -> None:
        """Weight each entry by this expression of the tree, as ROOT's event weight."""
        self._weight = str(branch)
        if self._data is not None:
            self._weights = _column(self._data, self._weight)

    def SetTrainingDataSet(self, train: Any) -> None:
        """Choose the entries the network learns from: a cut, or an event list."""
        self._training = _entries(train, self._data)

    def SetTestDataSet(self, test: Any) -> None:
        """Choose the entries the network is only checked on: a cut, or an event list."""
        self._test = _entries(test, self._data)

    def _build(self) -> None:
        """Instantiate the network from the layout string, as ROOT's ``BuildNetwork``."""
        structure = self._structure
        inputs = _input_of(structure)
        if not inputs:
            Error(_where("BuildNetwork()"), "malformed structure. No input layer.")
            return
        if not _output_of(structure):
            Error(_where("BuildNetwork()"), "malformed structure. No output layer.")
            return
        for name in _tokens(inputs):
            neuron = TNeuron(ENeuronType.kOff, name)
            self._first_layer.append(neuron)
            self._network.append(neuron)
        self._build_hidden(_hidden_of(structure))
        self._build_last(
            _output_of(structure), _atoi(_hidden_of(structure).split(":")[-1])
        )

    def _build_hidden(self, hidden: str) -> None:
        """Add the hidden layers, each neuron fed by every neuron of the layer before."""
        sizes = _hidden_sizes(hidden)
        start, stop = 0, len(self._network)
        for layer, count in enumerate(sizes, start=1):
            before = len(self._network)
            for index in range(count):
                neuron = TNeuron(self._type, f"HiddenL{layer}:N{index}", "",
                                 self._ext_f, self._ext_d)
                self._network.append(neuron)
                for previous in self._network[start:stop]:
                    self._synapses.append(TSynapse(previous, neuron))
            # ROOT tells a hidden layer which neurons it holds for a softmax - every layer
            # but the last, whose neurons the output layer's own construction covers.
            if layer < len(sizes):
                self._own_layers(before)
            start, stop = before, len(self._network)

    def _build_last(self, output: str, previous: int) -> None:
        """Add the output layer, whose numerator ROOT takes from the last hidden layer."""
        names = _tokens(output)
        if self._structure.endswith("!"):
            self._structure = self._structure[:-1]
            self._out_type = ENeuronType.kSigmoid if len(names) == 1 else ENeuronType.kSoftmax
        stop = len(self._network)
        start = stop - previous
        for name in names:
            neuron = TNeuron(self._out_type, name)
            for before in self._network[start:stop]:
                self._synapses.append(TSynapse(before, neuron))
            self._last_layer.append(neuron)
            self._network.append(neuron)
        self._own_layers(stop)

    def _own_layers(self, start: int) -> None:
        """Tell the neurons from ``start`` on which of their layer they are, for a softmax."""
        for neuron in self._network[start:]:
            for mate in self._network[start:]:
                neuron.AddInLayer(mate)

    def _attach_data(self) -> None:
        """Point the input and output neurons at the tree's columns, as ``AttachData`` does."""
        self._row = [0]
        self._attached = int(self._data.GetEntries())
        self._tree_weight = float(self._data.GetWeight())
        self._current_tree = int(self._data.GetTreeNumber())
        for neuron, name in zip(self._first_layer, _tokens(_input_of(self._structure)),
                                strict=False):
            self._use_branch(neuron, name)
        for neuron, name in zip(self._last_layer, _tokens(_output_of(self._structure)),
                                strict=False):
            self._use_branch(neuron, name)
        self._weights = _column(self._data, self._weight)

    def _use_branch(self, neuron: TNeuron, name: str) -> None:
        """Read one expression, normalising it only when the layout asked with ``@``."""
        normalised = name.startswith("@")
        neuron.UseBranch(self._data, name[1:] if normalised else name)
        # The neuron reads the entry this network is on, not one of its own.
        neuron._row = self._row
        if not normalised:
            neuron.SetNormalisation(0.0, 1.0)

    def _get_entry(self, entry: Any) -> None:
        """Read one entry: ROOT's ``GetEntry``, which also says the neurons' buffers are old."""
        if self._data is None:
            return
        self._data.GetEntry(int(entry))
        # A tree that grew or shrank since the last read is read afresh first, which makes
        # the neurons' own pointer to the current entry again - so the entry is set after it.
        if self._data.GetEntries() != self._attached:
            self._attach_data()
        self._row[0] = int(entry)
        if self._data.GetTreeNumber() != self._current_tree:
            self._current_tree = int(self._data.GetTreeNumber())
            self._tree_weight = float(self._data.GetWeight())
        for neuron in self._network:
            neuron.SetNewEvent()

    def _event_weight(self, entry: int) -> float:
        """What this entry counts for: the event weight times the tree's own."""
        weights = self._weights
        return 1.0 if weights is None else float(weights[entry]) * self._tree_weight

    # -- training ---------------------------------------------------------------------

    def Train(self, nEpoch: Any, option: Any = "text", minE: Any = 0.0) -> None:
        """Train for ``nEpoch`` epochs, printing what ``option`` asks for.

        ``text`` prints an epoch's two errors, ``graph`` draws them, ``update=N`` says how
        often, ``+`` keeps the weights it has instead of randomising them, and
        ``minErrorTrain``/``minErrorTest`` stop when an error is below ``minE``.
        """
        choices = _options(str(option).lower())
        if self._data is None or self._training is None or self._test is None:
            Error(_where("Train"),
                  "Training/Test samples still not defined. Cannot train the neural network")
            return
        Info(_where("Train"), "Using %d train and %d test entries.",
             len(self._training), len(self._test))
        if choices.verbosity % 2:
            print("Training the Neural Network")
        epochs = max(int(nEpoch), 0)
        plot = _Plot(epochs, choices.new_canvas) if choices.verbosity // 2 else None
        if "+" not in str(option):
            self.Randomize()
        self._prepare()
        self._run(epochs, minE, choices, plot)
        if choices.verbosity % 2:
            print("Training done.")
        if plot is not None:
            plot.finish()

    def _prepare(self) -> None:
        """Start a training: no remembered step, and the direction and BFGS state empty."""
        self._last_alpha = 0.0
        size = len(self._network) + len(self._synapses)
        self._buffer = [0.0] * size
        self._direction = [0.0] * size
        matrix = size if self._method == ELearningMethod.kBFGS else 1
        self._bfgsh = np.zeros((matrix, matrix))
        self._gamma = np.zeros((matrix, 1))
        self._delta_matrix = np.zeros((matrix, 1))

    def _run(self, epochs: int, minE: float, choices: _Options, plot: _Plot | None
             ) -> tuple[float, float]:
        """The epoch loop, which is where the learning happens; returns the last errors.

        ROOT's loop tests its two stopping errors before each epoch, and a step that fails -
        a line search that finds no interval, an error that has gone to not-a-number - still
        finishes the epoch it is in: ROOT ends the loop by setting its counter to the count,
        so that epoch's errors are computed and printed like any other's.
        """
        step = self._steps()[self._method]
        training_e = test_e = 1e10
        for epoch in range(epochs):
            if _small_enough(choices, minE, training_e, test_e):
                break
            training_e, test_e, stop = self._an_epoch(step(epoch), epoch, epochs, choices, plot)
            if stop:
                break
        return training_e, test_e

    def _an_epoch(self, stop: bool, epoch: int, epochs: int, choices: _Options,
                  plot: _Plot | None) -> tuple[float, float, bool]:
        """One epoch's errors, and what is printed and drawn of them.

        The epoch is finished even when its step failed: ROOT ends the loop by setting its
        counter to the count, so the errors of the epoch it failed in are still computed.
        """
        if math.isnan(self._dataset_error(EDataSet.kTraining)):
            Error(_where("TMultiLayerPerceptron::Train()"), "Stop.")
            stop = True
        training_e = self._mean_error(EDataSet.kTraining)
        test_e = self._mean_error(EDataSet.kTest)
        due = not (epoch % choices.stepping) or epoch == epochs - 1
        self._reported(epoch, training_e, test_e, due, choices, plot, epochs)
        return training_e, test_e, stop

    def _reported(self, epoch: int, training_e: float, test_e: float, due: bool,
                  choices: _Options, plot: _Plot | None, epochs: int) -> None:
        """An epoch's line of text, when it is due one, and its two points on the curves."""
        if choices.verbosity % 2 and due:
            print(f"Epoch: {epoch} learn={_number(training_e)} test={_number(test_e)}")
        if plot is None:
            return
        plot.point(epoch, training_e, test_e, epochs)
        if due:
            plot.update()

    def _mean_error(self, which: EDataSet) -> float:
        """The root-mean-square error of one sample, which is what ROOT prints."""
        chosen: Any = self._training if which == EDataSet.kTraining else self._test
        count = 1 if chosen is None else len(chosen)
        return math.sqrt(self._dataset_error(which) / count)

    def _steps(self) -> dict[ELearningMethod, Any]:
        """Each learning method's one epoch."""
        return {
            ELearningMethod.kStochastic: self._step_stochastic,
            ELearningMethod.kBatch: self._step_batch,
            ELearningMethod.kSteepestDescent: self._step_steepest,
            ELearningMethod.kRibierePolak: self._step_ribiere,
            ELearningMethod.kFletcherReeves: self._step_fletcher,
            ELearningMethod.kBFGS: self._step_bfgs,
        }

    def _step_stochastic(self, epoch: int) -> bool:
        """ROOT's ``MLP_Stochastic``: a step after every entry, in a shuffled order."""
        self._stochastic()
        return False

    def _step_batch(self, epoch: int) -> bool:
        """ROOT's ``MLP_Batch``: one step down the gradient of the whole sample."""
        self.ComputeDEDw()
        self._batch()
        return False

    def _step_steepest(self, epoch: int) -> bool:
        """The steepest descent, with the line search that makes it usable."""
        self.ComputeDEDw()
        self._steepest_dir()
        if self._line_search():
            self._batch()
        return False

    def _step_ribiere(self, epoch: int) -> bool:
        """Conjugate gradients with Polak and Ribiere's ``beta``."""
        self.ComputeDEDw()
        if not epoch % self._reset:
            self._steepest_dir()
        else:
            # ROOT's ``prod`` is ``-sum(dir * dedw)``, so its beta is the sum plus the norm.
            beta = (self._norm_squared() + self._deriv_dir()) / self._norm_squared(
                self._direction
            )
            self._conjugate_dir(beta)
        if self._line_search():
            self._batch()
        return False

    def _step_fletcher(self, epoch: int) -> bool:
        """Conjugate gradients with Fletcher and Reeves' ``beta``."""
        self.ComputeDEDw()
        if not epoch % self._reset:
            self._steepest_dir()
        else:
            self._conjugate_dir(self._norm_squared() / self._norm_squared(self._direction))
        if self._line_search():
            self._batch()
        return False

    def _step_bfgs(self, epoch: int) -> bool:
        """BFGS: the quasi-Newton direction, with a reset when the search fails."""
        self._set_gamma_delta()
        if not epoch % self._reset:
            self._steepest_dir()
            self._bfgsh = np.eye(self._bfgsh.shape[0])
        elif self._bfgs_h():
            self._steepest_dir()
            self._bfgsh = np.eye(self._bfgsh.shape[0])
        else:
            self._bfgs_dir()
        if self._deriv_dir() > 0:
            self._steepest_dir()
            self._bfgsh = np.eye(self._bfgsh.shape[0])
        if self._line_search():
            self._bfgsh = np.eye(self._bfgsh.shape[0])
            self._steepest_dir()
            if self._line_search():
                Error(_where("TMultiLayerPerceptron::Train()"), "Line search fail")
                return True
        return False

    def _weights_of(self) -> list[Any]:
        """Every weight in ROOT's order: the neurons' biases, then the synapses'."""
        return [*self._network, *self._synapses]

    def _accumulated(self) -> list[float]:
        """Every weight's summed ``GetDeDw``, in the same order."""
        return [neuron.GetDEDw() for neuron in self._weights_of()]

    def _set_dedw(self, values: list[float]) -> None:
        """Store a pass's summed derivatives back where ``GetDEDw`` reads them."""
        for item, value in zip(self._weights_of(), values, strict=True):
            item.SetDEDw(value)

    def ComputeDEDw(self) -> None:
        """Sum every weight's ``GetDeDw`` over the training sample, divided by its length."""
        self._set_dedw([0.0] * (len(self._network) + len(self._synapses)))
        chosen: Any = self._training
        if chosen is None:
            chosen = np.arange(int(self._data.GetEntries()), dtype=np.int64)
        if not len(chosen):
            return
        for entry in chosen:
            self._get_entry(entry)
            weight = self._event_weight(int(entry))
            for synapse in self._synapses:
                synapse.SetDEDw(synapse.GetDEDw() + synapse.GetDeDw() * weight)
            for neuron in self._network:
                neuron.SetDEDw(neuron.GetDEDw() + neuron.GetDeDw() * weight)
        self._set_dedw([value / len(chosen) for value in self._accumulated()])

    def _batch(self) -> None:
        """ROOT's ``MLP_Batch``: one step of ``eta`` along every summed derivative."""
        self._eta *= self._eta_decay
        for index, item in enumerate(self._weights_of()):
            self._buffer[index] = (
                -self._eta * (item.GetDEDw() + self._delta) + self._epsilon * self._buffer[index]
            )
            item.SetWeight(item.GetWeight() + self._buffer[index])

    def _stochastic(self) -> None:
        """ROOT's ``MLP_Stochastic``: a step after each entry of a shuffled sample."""
        sample: Any = self._training
        entries = list(range(len(sample)))
        self._eta *= self._eta_decay
        self._shuffle(entries)
        for position in entries:
            self._get_entry(sample[position])
            for neuron in self._first_layer:
                neuron.GetDeDw()  # ROOT forces the pass before any weight moves
            self._walk()

    def _walk(self) -> None:
        """Move every weight once, for the entry just read."""
        for index, item in enumerate(self._weights_of()):
            self._buffer[index] = (
                -self._eta * (item.GetDeDw() + self._delta) + self._epsilon * self._buffer[index]
            )
            item.SetWeight(item.GetWeight() + self._buffer[index])

    def _shuffle(self, index: list[int]) -> None:
        """ROOT's ``Shuffle``: every position swapped with one drawn below the last."""
        from ..core.randoms import TRandom3

        drawn = TRandom3(int(time.time()) if self._seed is None else self._seed)
        last = len(index) - 1
        for position in range(len(index)):
            other = int(drawn.Rndm() * last)
            index[other], index[position] = index[position], index[other]

    def Randomize(self, seed: Any = None) -> None:
        """Give every weight a random start, ROOT's own: uniform in [-0.5, 0.5).

        ROOT seeds the generator it draws with from the clock, so its own runs do not
        repeat; ``seed`` - not ROOT's argument - fixes it for a test that must.
        """
        from ..core.randoms import TRandom3

        drawn = TRandom3(int(time.time()) if seed is None else int(seed))
        for synapse in self._synapses:
            synapse.SetWeight(drawn.Rndm() - 0.5)
        for neuron in self._network:
            neuron.SetWeight(drawn.Rndm() - 0.5)

    # -- the directions and the line search --------------------------------------------

    def _steepest_dir(self) -> None:
        """Set the direction to the steepest descent, ``-dedw``."""
        self._direction = [-value for value in self._accumulated()]

    def _conjugate_dir(self, beta: float) -> None:
        """Set the direction to ``-dedw + beta * direction``, as conjugate gradients do."""
        self._direction = [
            -value + beta * old for value, old in zip(self._accumulated(), self._direction,
                                                      strict=True)
        ]

    def _norm_squared(self, values: list[Any] | list[float] | None = None) -> float:
        """The squared length of the gradient, or of a direction given."""
        values = self._accumulated() if values is None else values
        return sum(float(value) * float(value) for value in values)

    def _direction_projection(self) -> float:
        """``sum(dir * dedw)``: how much of the old direction points down the gradient."""
        return sum(float(old) * float(value)
                   for old, value in zip(self._direction, self._accumulated(), strict=True))

    def _deriv_dir(self) -> float:
        """The derivative of the error along the direction."""
        return self._direction_projection()

    def _set_gamma_delta(self) -> None:
        """ROOT's ``SetGammaDelta``: the gradient's change and the weights' change.

        The "old" gradient is the one the previous epoch left summed, which ROOT reads
        before it computes this epoch's - so these are the difference of two passes.
        """
        before = self._accumulated()
        self._gamma[:, 0] = [-value for value in before]
        self._delta_matrix[:, 0] = self._buffer
        self.ComputeDEDw()
        self._gamma[:, 0] = [
            new - old for old, new in zip(before, self._accumulated(), strict=True)
        ]

    def _bfgs_h(self) -> bool:
        """ROOT's ``GetBFGSH``: update the Hessian estimate; true if it cannot be."""
        product = float((self._gamma.T @ self._delta_matrix)[0, 0])
        if product == 0.0:
            return True
        a_hg = self._bfgsh @ self._gamma
        g_hg = float((self._gamma.T @ a_hg)[0, 0])
        a = 1.0 / product
        factor = 1.0 + g_hg * a
        delta = self._delta_matrix
        result = (delta @ delta.T) * factor
        result -= delta @ (self._gamma.T @ self._bfgsh) + a_hg @ delta.T
        result *= a
        self._bfgsh += result
        return False

    def _bfgs_dir(self) -> None:
        """Set the direction to ``-H * dedw``, the quasi-Newton step."""
        gradient = np.array(self._accumulated(), dtype=float).reshape(-1, 1)
        self._direction = [float(value) for value in (-(self._bfgsh @ gradient))[:, 0]]

    def _line(self, origin: list[float], dist: float) -> None:
        """Put the weights at ``origin + dist * direction``."""
        for item, start, step in zip(self._weights_of(), origin, self._direction, strict=True):
            item.SetWeight(start + step * dist)

    def _line_search(self) -> bool:
        """ROOT's ``LineSearch``: the parabola's bottom through a bracketing triplet.

        Returns true when no triplet could be found, which is what ROOT does with the
        result - the caller falls back to a batch step - and leaves the weights where they
        were. ``buffer`` is left holding the weights' change, for the next epoch's BFGS.
        """
        origin = [item.GetWeight() for item in self._weights_of()]
        err1 = self._dataset_error(EDataSet.kTraining)
        alpha1 = 0.0
        alpha2 = min(max(self._last_alpha, 0.01), 2.0)
        alpha3 = alpha2
        self._line(origin, alpha2)
        err2 = err3 = self._dataset_error(EDataSet.kTraining)
        if err1 > err2:
            bracketed = self._stretch(origin, err1, alpha2, err2)
        else:
            bracketed = self._shrink(origin, err1, alpha2, err2)
        if bracketed is None:
            self._line(origin, 0.0)
            return True
        alpha1, err1, alpha2, err2, alpha3, err3 = bracketed
        self._bottom(origin, (alpha1, err1), (alpha2, err2), (alpha3, err3))
        self._store_step(origin)
        return False

    def _stretch(self, origin: list[float], err1: float, alpha2: float, err2: float
                 ) -> tuple[float, float, float, float, float, float] | None:
        """Widen the interval until the error rises again: ROOT's first loop.

        ``err1`` is the origin's own error, at ``alpha1``, and is kept as the triplet's
        first point until a step improves on it.
        """
        alpha1, alpha3, err3 = 0.0, alpha2, err2
        for _ in range(100):
            alpha3 *= self._tau
            self._line(origin, alpha3)
            err3 = self._dataset_error(EDataSet.kTraining)
            if err3 > err2:
                return alpha1, err1, alpha2, err2, alpha3, err3
            alpha1, err1, alpha2, err2 = alpha2, err2, alpha3, err3
        return None

    def _shrink(self, origin: list[float], err1: float, alpha2: float, err2: float
                ) -> tuple[float, float, float, float, float, float] | None:
        """Narrow the interval until the error falls: ROOT's second loop."""
        alpha1, alpha3, err3 = 0.0, alpha2, err2
        for _ in range(100):
            alpha2 /= self._tau
            self._line(origin, alpha2)
            err2 = self._dataset_error(EDataSet.kTraining)
            if err1 > err2:
                return alpha1, err1, alpha2, err2, alpha3, err3
            alpha3, err3 = alpha2, err2
        self._last_alpha = 0.05
        return None

    def _bottom(self, origin: list[float], one: tuple[float, float],
                two: tuple[float, float], three: tuple[float, float]) -> None:
        """Put the weights at the bottom of the parabola through ROOT's three points."""
        (alpha1, err1), (alpha2, err2), (alpha3, err3) = one, two, three
        bottom = 0.5 * (
            alpha1
            + alpha3
            - (err3 - err1)
            / ((err3 - err2) / (alpha3 - alpha2) - (err2 - err1) / (alpha2 - alpha1))
        )
        self._last_alpha = min(bottom, 10000.0)
        self._line(origin, self._last_alpha)
        self._dataset_error(EDataSet.kTraining)

    def _store_step(self, origin: list[float]) -> None:
        """Keep the weights' change, which the next epoch's BFGS reads as ``delta``."""
        self._buffer = [
            item.GetWeight() - start
            for item, start in zip(self._weights_of(), origin, strict=True)
        ]

    # -- the errors -------------------------------------------------------------------

    def GetError(self, which: Any) -> float:
        """The error of one entry, ``GetError(event)``, or of a whole sample.

        ``GetError(EDataSet.kTraining)`` is the summed error of the training sample; the
        same argument as a plain number is one entry's error, as ROOT resolves it.
        """
        if isinstance(which, EDataSet):
            return self._dataset_error(which)
        return self._event_error(int(which))

    def _dataset_error(self, which: EDataSet) -> float:
        """The sum of every entry's error in one of the two samples."""
        chosen: Any = self._training if which == EDataSet.kTraining else self._test
        if chosen is None:
            if self._data is None:
                return 0.0
            chosen = np.arange(int(self._data.GetEntries()), dtype=np.int64)
        return sum(self._event_error(int(entry)) for entry in chosen)

    def _event_error(self, event: int) -> float:
        """One entry's error, by the output layer's own error function."""
        self._get_entry(event)
        if not self._last_layer:
            return 0.0
        if self._out_type == ENeuronType.kSigmoid:
            error = self._cross_entropy_binary()
        elif self._out_type == ENeuronType.kSoftmax:
            error = self._cross_entropy()
        else:
            error = self._sum_square_error()
        return error * self._event_weight(event)

    def _sum_square_error(self) -> float:
        """One half of the summed squares of the outputs' errors."""
        return sum(neuron.GetError() ** 2 for neuron in self._last_layer) / 2.0

    def _cross_entropy_binary(self) -> float:
        """The binary cross-entropy of a sigmoid output layer, as ROOT computes it."""
        error = 0.0
        for neuron in self._last_layer:
            output, target = neuron.GetValue(), neuron.GetTarget()
            if target < EPSILON:
                error = LARGEST if output == 1.0 else error - math.log(1 - output)
            elif 1 - target < EPSILON:
                error = LARGEST if output == 0.0 else error - math.log(output)
            elif output in (0.0, 1.0):
                error = LARGEST
            else:
                error -= target * math.log(output / target) + (1 - target) * math.log(
                    (1 - output) / (1 - target)
                )
        return error

    def _cross_entropy(self) -> float:
        """The 1-of-c cross-entropy of a softmax output layer, as ROOT computes it."""
        error = 0.0
        for neuron in self._last_layer:
            output, target = neuron.GetValue(), neuron.GetTarget()
            if target > EPSILON:
                error = LARGEST if output == 0.0 else error - target * math.log(output / target)
        return error

    # -- the results ------------------------------------------------------------------

    def Result(self, event: Any, index: Any = 0) -> float:
        """The value of the ``index``th output neuron for one entry of the tree."""
        self._get_entry(int(event))
        out = self._last_layer[int(index)] if 0 <= int(index) < len(self._last_layer) else None
        return 0.0 if out is None else out.GetValue()

    def Evaluate(self, index: Any, params: Any) -> float:
        """The ``index``th output for a set of inputs, one per input neuron."""
        for neuron in self._network:
            neuron.SetNewEvent()
        for neuron, value in zip(self._first_layer, params, strict=False):
            neuron.ForceExternalValue(value)
        out = self._last_layer[int(index)] if 0 <= int(index) < len(self._last_layer) else None
        return 0.0 if out is None else out.GetValue()

    def DrawResult(self, index: Any = 0, option: Any = "test") -> None:
        """Draw the output's distribution over one sample, or output against target."""
        from ..core.directories import gDirectory
        from ..core.hists import TH1D, TH2D
        from ..graphics.canvas import TCanvas

        opt = str(option).lower()
        out = self._last_layer[int(index)] if 0 <= int(index) < len(self._last_layer) else None
        if out is None:
            Error(_where("DrawResult()"), "no such output.")
            return
        if "nocanv" not in opt:
            TCanvas("NNresult", "Neural Net output")
        events, setname = self._sample_of(opt, int(index))
        if self._data is None or events is None:
            Error(_where("DrawResult()"), "no dataset.")
            return
        if "comp" in opt:
            self._draw_comparison(gDirectory, TH2D, out, events, setname)
            return
        self._draw_histogram(gDirectory, TH1D, events, int(index), setname, opt)

    def _draw_histogram(self, directory: Any, kind: Any, events: Any, index: int,
                        setname: str, opt: str) -> None:
        """One output's distribution over a sample, and the other sample's over it."""
        hist = self._drawn(directory, kind, setname)
        hist.Reset()
        for entry in events:
            hist.Fill(self.Result(int(entry), index))
        hist.Draw()
        if "train" in opt and "test" in opt:
            self._draw_over(directory, kind, self._training, index)

    def _sample_of(self, opt: str, index: int) -> tuple[Any, str]:
        """Which sample DrawResult draws, and the name ROOT gives the histogram."""
        if "train" in opt:
            return self._training, f"train{index}"
        if "test" in opt:
            return self._test, f"test{index}"
        return None, ""

    def _drawn(self, directory: Any, kind: Any, setname: str) -> Any:
        """The histogram of that name the directory holds, or a new one.

        ROOT makes it from 1 to -1, which is a histogram that takes its range from what is
        filled into it, so a network's outputs need no range told to them.
        """
        name = f"MLP_{setname}"
        found = directory.Get(name)
        return found if found is not None else kind(name, name, 50, 1, -1)

    def _draw_over(self, directory: Any, kind: Any, events: Any, index: int) -> None:
        """Draw a second sample's outputs over the first's, as ROOT's two-sample option."""
        hist = self._drawn(directory, kind, "test")
        hist.Reset()
        for entry in events:
            hist.Fill(self.Result(int(entry), index))
        hist.Draw("same")

    def _draw_comparison(self, directory: Any, kind: Any, out: TNeuron, events: Any,
                         setname: str) -> None:
        """Draw every entry's output against its target, as ROOT's ``comp`` does."""
        name = f"MLP_{setname}_comp"
        found = directory.Get(name)
        hist = found if found is not None else kind(name, name, 50, -1, 1, 50, -1, 1)
        hist.Reset()
        norm = out.GetNormalisation()
        for entry in events:
            self._get_entry(int(entry))
            hist.Fill(out.GetValue(), (out.GetBranch() - norm[1]) / norm[0])
        hist.Draw()

    # -- the weights on disk ----------------------------------------------------------

    def DumpWeights(self, filename: Any = "-") -> bool:
        """Write the normalisations and the weights, one number per line, as ROOT does.

        The lines and the three comments are ROOT's exactly; the digits are not - ROOT's
        stream keeps six significant digits and loses the rest, where these are written
        with enough that ``LoadWeights`` gives back the same network.
        """
        name = str(filename)
        if not name:
            Error(_where("TMultiLayerPerceptron::DumpWeights()"), "Invalid file name")
            return False
        lines = ["#input normalization"]
        lines += [self._pair(neuron.GetNormalisation()) for neuron in self._first_layer]
        lines.append("#output normalization")
        lines += [self._pair(neuron.GetNormalisation()) for neuron in self._last_layer]
        lines.append("#neurons weights")
        lines += [f"{neuron.GetWeight():.{DIGITS}g}" for neuron in self._network]
        lines.append("#synapses weights")
        lines += [f"{synapse.GetWeight():.{DIGITS}g}" for synapse in self._synapses]
        text = "\n".join(lines) + "\n"
        if name == "-":
            print(text, end="")
        else:
            with open(name, "w", encoding="utf-8") as dumped:
                dumped.write(text)
        return True

    @staticmethod
    def _pair(norm: list[float]) -> str:
        """One normalisation as ROOT writes it: the RMS, a space, the mean."""
        return f"{norm[0]:.{DIGITS}g} {norm[1]:.{DIGITS}g}"

    def LoadWeights(self, filename: Any = "") -> bool:
        """Read the weights ``DumpWeights`` wrote back into the network.

        ROOT reads the two normalisations as ``Float_t``, losing what a float cannot hold,
        and this does the same: it is part of how a ROOT-trained network behaves. The
        weights themselves are read as doubles.
        """
        name = str(filename)
        if not name:
            Error(_where("TMultiLayerPerceptron::LoadWeights()"), "Invalid file name")
            return False
        with open(name, encoding="utf-8") as dumped:
            numbers = _sentences(dumped.read())
        taken = iter(numbers)
        self._load_norms(self._first_layer, taken)
        self._load_norms(self._last_layer, taken)
        for neuron in self._network:
            neuron.SetWeight(next(taken))
        for synapse in self._synapses:
            synapse.SetWeight(next(taken))
        return True

    @staticmethod
    def _load_norms(layer: list[TNeuron], taken: Any) -> None:
        """One layer's normalisations, as ROOT reads them: two floats, mean last."""
        for neuron in layer:
            rms = float(np.float32(next(taken)))
            mean = float(np.float32(next(taken)))
            neuron.SetNormalisation(mean, rms)

    # -- what the network is drawn as -------------------------------------------------

    def Draw(self, option: Any = "") -> None:
        """Draw the network: neurons as disks, synapses as lines as thick as their weight."""
        sizes = self._layer_sizes()
        layers = len(sizes)
        xstep = 1.0 / (layers + 1.0)
        self._drawn_synapses(sizes, xstep)
        self._drawn_neurons(sizes, xstep)
        self._drawn_labels(sizes, layers, xstep)

    def _drawn_synapses(self, sizes: list[int], xstep: float) -> None:
        """One line per synapse, as thick as its weight, between the two layers it joins."""
        from ..graphics.shapes import TLine

        heaviest = max([synapse.GetWeight() for synapse in self._synapses] + [0.0])
        scale = heaviest if heaviest else 1.0
        drawn = iter(self._synapses)
        for layer in range(len(sizes) - 1):
            ystep_this = 1.0 / (sizes[layer] + 1.0)
            ystep_next = 1.0 / (sizes[layer + 1] + 1.0)
            for one in range(sizes[layer]):
                for two in range(sizes[layer + 1]):
                    line = TLine(xstep * (layer + 1), ystep_this * (one + 1),
                                 xstep * (layer + 2), ystep_next * (two + 1))
                    line.Draw()
                    synapse = next(drawn, None)
                    if synapse is not None:
                        self._dress_synapse(line, synapse.GetWeight() / scale)

    @staticmethod
    def _drawn_neurons(sizes: list[int], xstep: float) -> None:
        """One disk per neuron, which is ROOT's blue marker of size 2.5."""
        from ..graphics.shapes import TMarker

        for layer, count in enumerate(sizes):
            ystep = 1.0 / (count + 1.0)
            for index in range(count):
                marker = TMarker(xstep * (layer + 1), ystep * (index + 1), 20)
                marker.SetMarkerColor(4)
                marker.SetMarkerSize(2.5)  # ROOT's NeuronSize
                marker.Draw()

    def _drawn_labels(self, sizes: list[int], layers: int, xstep: float) -> None:
        """The input expressions on the left of the drawing, the outputs' names on the right."""
        from ..graphics.text import TText

        ystep = 1.0 / (sizes[0] + 1.0)
        for index, name in enumerate(_tokens(_input_of(self._structure))):
            TText(0.5 * xstep, ystep * (index + 1), name).Draw()
        ystep = 1.0 / (len(self._last_layer) + 1.0)
        for index, neuron in enumerate(self._last_layer):
            TText(xstep * layers, ystep * (index + 1), neuron.GetName()).Draw()

    @staticmethod
    def _dress_synapse(line: Any, share: float) -> None:
        """Give a synapse's line the width and style its weight earns, as ROOT does."""
        line.SetLineWidth(int(share * 10.0))
        line.SetLineStyle(1)
        if abs(share) * 10.0 < 0.5:
            line.SetLineStyle(2)
        if abs(share) * 10.0 < 0.25:
            line.SetLineStyle(3)

    def _layer_sizes(self) -> list[int]:
        """How many neurons each layer has, input and output layers included."""
        structure = self._structure
        return [
            len(_tokens(_input_of(structure))),
            *_hidden_sizes(_hidden_of(structure)),
            len(_tokens(_output_of(structure))),
        ]

    # -- the network as a standalone function -----------------------------------------

    def Export(self, filename: Any = "NNfunction", language: Any = "C++") -> None:
        """Write the trained network as a function of any language ROOT's ``Export`` writes.

        ``C++`` writes a header and a source, ``FORTRAN`` a source and ``sigmoid.f``, and
        ``PYTHON`` a module with a class of the file's name. The names ROOT gives the
        functions in them are the objects' addresses, which is what its own dump has; here
        they are this process's, so they differ from run to run as ROOT's do.
        """
        lg = str(language).upper()
        if self._type == ENeuronType.kExternal:
            from ..core.messages import Warning

            Warning("TMultiLayerPerceptron::Export",
                    "Request to export a network using an external function")
        if lg == "C++":
            self._export_cxx(str(filename))
        elif lg == "FORTRAN":
            self._export_fortran(str(filename))
        elif lg == "PYTHON":
            self._export_python(str(filename))

    def _export_cxx(self, filename: str) -> None:
        """ROOT's C++ export: a class whose ``Value`` is the network."""
        base = filename.rsplit("/", 1)[-1]
        header, source = _Writer(filename + ".h"), _Writer(filename + ".cxx")
        header.line(f"#ifndef {base}_h")
        header.line(f"#define {base}_h")
        header.line("")
        header.line(f"class {base} {{ ")
        header.line("public:")
        header.line(f"   {base}() {{}}")
        header.line(f"   ~{base}() {{}}")
        source.line(f'#include "{filename}.h"')
        source.line("#include <cmath>")
        source.line("")
        inputs = "".join(f",double in{i}" for i in range(len(self._first_layer)))
        header.line(f"   double Value(int index{inputs});")
        source.line(f"double {base}::Value(int index{inputs}) {{")
        self._cxx_inputs(source, "in")
        self._cxx_switch(source)
        header.line("   double Value(int index, double* input);")
        source.line(f"double {base}::Value(int index, double* input) {{")
        self._cxx_inputs(source, "input[", "]")
        self._cxx_switch(source)
        header.line("private:")
        for index in range(len(self._first_layer)):
            header.line(f"   double input{index};")
        self._cxx_neurons(header, source)
        for synapse in self._synapses:
            header.line(f"   double synapse{_named(synapse)}();")
            source.line(f"double {base}::synapse{_named(synapse)}() {{")
            source.line(f"   return (neuron{_named(synapse.GetPre())}()*"
                        f"{synapse.GetWeight()});")
            source.line("}")
            source.line("")
        header.line("};")
        header.line("")
        header.line(f"#endif // {base}_h")
        header.line("")
        header.close()
        source.close()
        print(f"{filename}.h and {filename}.cxx created.")

    def _cxx_inputs(self, source: _Writer, start: str, end: str = "") -> None:
        """Normalise each input, as the exported function's first lines do."""
        for index, neuron in enumerate(self._first_layer):
            norm = neuron.GetNormalisation()
            source.line(f"   input{index} = ({start}{index}{end} - {norm[1]})/{norm[0]};")

    def _cxx_switch(self, source: _Writer) -> None:
        """The branch of the network one output index asks for."""
        source.line("   switch(index) {")
        for index, neuron in enumerate(self._last_layer):
            source.line(f"     case {index}:")
            source.line(f"         return neuron{_named(neuron)}();")
        source.line("     default:")
        source.line("         return 0.;")
        source.line("   }")
        source.line("}")
        source.line("")

    def _cxx_neurons(self, header: _Writer, source: _Writer) -> None:
        """One function per neuron: its bias, its synapses, and its activation."""
        plain = iter(range(len(self._first_layer)))
        for neuron in self._network:
            name = _named(neuron)
            if neuron.GetPre(0) is None:
                index = next(plain)
                header.line(f"   double neuron{name}();")
                source.line(f"double neuron{name}() {{")
                source.line(f"   return input{index};")
                source.line("}")
                source.line("")
                continue
            header.line(f"   double input{name}();")
            source.line(f"double input{name}() {{")
            source.line(f"   double input = {neuron.GetWeight()};")
            for position in range(len(neuron._pre)):
                source.line(f"   input += synapse{_named(neuron.GetPre(position))}();")
            source.line("   return input;")
            source.line("}")
            source.line("")
            header.line(f"   double neuron{name}();")
            source.line(f"double neuron{name}() {{")
            source.line(f"   double input = input{name}();")
            source.line(self._cxx_activation(neuron))
            source.line("}")
            source.line("")

    def _cxx_activation(self, neuron: TNeuron) -> str:
        """The one line of an exported neuron that applies its activation."""
        norm = neuron.GetNormalisation()
        kind = neuron.GetType()
        if kind == ENeuronType.kSigmoid:
            body = "((input < -709. ? 0. : (1/(1+exp(-input)))) * "
        elif kind == ENeuronType.kLinear:
            body = "(input * "
        elif kind == ENeuronType.kTanh:
            body = "(tanh(input) * "
        elif kind == ENeuronType.kGauss:
            body = "(exp(-input*input) * "
        elif kind == ENeuronType.kSoftmax:
            mates = " + ".join(
                f"exp(input{_named(neuron.GetInLayer(n))}())"
                for n in range(len(neuron._layer))
            )
            body = f"(exp(input) / ({mates}) * "
        else:
            body = "(0.0 * "
        return f"   return {body}{norm[0]})+{norm[1]};"

    def _export_fortran(self, filename: str) -> None:
        """ROOT's FORTRAN export, which also writes the ``sigmoid.f`` it calls."""
        _sigmoid_file()
        source = _Writer(filename + ".f")
        count = len(self._first_layer)
        self._fortran_main(source, filename, count)
        source.line("C --- First and Hidden layers")
        self._fortran_neurons(source, count)
        source.line("C --- Synapses")
        self._fortran_synapses(source, count)
        source.close()
        print(f"{filename}.f created.")

    def _fortran_main(self, source: _Writer, filename: str, count: int) -> None:
        """The function a caller reaches: its inputs, and one branch per output neuron."""
        source.line(f"      double precision function {filename}(x, index)")
        source.write(IMPLICIT)
        source.line(f"      double precision x({count})")
        source.line("")
        source.line("C --- Last Layer")
        for index, neuron in enumerate(self._last_layer):
            keyword = "      if" if not index else "      else if"
            source.line(f"{keyword} (index.eq.{index}) then")
            source.line(f"          {filename}=neuron{_named(neuron)}(x);")
        source.line("      else")
        source.line(f"          {filename}=0.d0")
        source.line("      endif")
        source.line("      end")

    def _fortran_neurons(self, source: _Writer, count: int) -> None:
        """One function per neuron: an input's normalisation, or its synapses and activation."""
        plain = iter(range(count))
        for neuron in self._network:
            name = _named(neuron)
            source.line(f"      double precision function neuron{name}(x)")
            source.write(IMPLICIT)
            source.line(f"      double precision x({count})")
            source.line("")
            if neuron.GetPre(0) is None:
                index = next(plain)
                norm = self._first_layer[index].GetNormalisation()
                source.line(f"      neuron{name} = (x({index + 1}) - {norm[1]}d0)/{norm[0]}d0")
                continue
            source.line(f"      neuron{name} = {neuron.GetWeight()}d0")
            for position in range(len(neuron._pre)):
                source.line(f"      neuron{name} = neuron{name}"
                            f" + synapse{_named(neuron.GetPre(position))}(x)")
            source.write(self._fortran_activation(neuron))
            source.line("      end")

    def _fortran_synapses(self, source: _Writer, count: int) -> None:
        """One function per synapse: its pre-neuron's output times its weight."""
        for synapse in self._synapses:
            source.line(f"      double precision function synapse{_named(synapse)}(x)")
            source.write(IMPLICIT)
            source.line(f"      double precision x({count})")
            source.line("")
            source.line(f"      synapse{_named(synapse)}=neuron{_named(synapse.GetPre())}"
                        f"(x)*{synapse.GetWeight()}d0")
            source.line("      end")
            source.line("")

    def _fortran_activation(self, neuron: TNeuron) -> str:
        """The FORTRAN lines that apply one neuron's activation, and its normalisation."""
        name = _named(neuron)
        norm = neuron.GetNormalisation()
        kind = neuron.GetType()
        lines = ""
        if kind in (ENeuronType.kSigmoid, ENeuronType.kTanh):
            call = "sigmoid" if kind == ENeuronType.kSigmoid else "tanh"
            lines += f"      neuron{name}= ({call}(neuron{name})*"
        elif kind == ENeuronType.kGauss:
            lines += f"      neuron{name}= (exp(-neuron{name}*neuron{name}))*"
        elif kind == ENeuronType.kSoftmax:
            mates = [neuron.GetInLayer(n) for n in range(len(neuron._layer))]
            lines += f"      div = exp(neuron{_named(mates[0])}())\n"
            for mate in mates[1:]:
                lines += f"      div = div + exp(neuron{_named(mate)}())\n"
            lines += f"      neuron{name}= (exp(neuron{name}) / div * "
        return lines + f"{norm[0]}d0)+{norm[1]}d0\n"

    def _export_python(self, filename: str) -> None:
        """ROOT's Python export: a class with one method per neuron and synapse."""
        body = _Writer(filename + ".py")
        body.line("from math import exp")
        body.line("")
        body.line("from math import tanh")
        body.line("")
        body.line(f"class {filename}:")
        self._python_value(body)
        self._python_neurons(body)
        for synapse in self._synapses:
            body.line(f"\tdef synapse{_named(synapse)}(self):")
            body.line(f"\t\treturn (self.neuron{_named(synapse.GetPre())}()*"
                      f"{synapse.GetWeight()})")
        body.close()
        print(f"{filename}.py created.")

    def _python_value(self, body: _Writer) -> None:
        """The ``value`` method: each input normalised, then the output index's neuron."""
        inputs = "".join(f",in{i}" for i in range(len(self._first_layer)))
        body.line(f"\tdef value(self,index{inputs}):")
        for index, neuron in enumerate(self._first_layer):
            norm = neuron.GetNormalisation()
            body.line(f"\t\tself.input{index} = (in{index} - {norm[1]})/{norm[0]}")
        for index, neuron in enumerate(self._last_layer):
            body.line(f"\t\tif index=={index}: return self.neuron{_named(neuron)}();")
        body.line("\t\treturn 0.")

    def _python_neurons(self, body: _Writer) -> None:
        """One method per neuron, which is its synapses' sum under its activation."""
        plain = iter(range(len(self._first_layer)))
        for neuron in self._network:
            body.line(f"\tdef neuron{_named(neuron)}(self):")
            if neuron.GetPre(0) is None:
                body.line(f"\t\treturn self.input{next(plain)}")
                continue
            body.line(f"\t\tinput = {neuron.GetWeight()}")
            for position in range(len(neuron._pre)):
                body.line(f"\t\tinput = input + self.synapse"
                          f"{_named(neuron.GetPre(position))}()")
            body.write(self._python_activation(neuron))

    def _python_activation(self, neuron: TNeuron) -> str:
        """The Python lines that apply one neuron's activation, and its normalisation."""
        norm = neuron.GetNormalisation()
        kind = neuron.GetType()
        head = ""
        if kind == ENeuronType.kSigmoid:
            head = f"\t\tif input<-709. : return {norm[1]}\n\t\treturn ((1/(1+exp(-input)))*"
        elif kind == ENeuronType.kLinear:
            head = "\t\treturn (input*"
        elif kind == ENeuronType.kTanh:
            head = "\t\treturn (tanh(input)*"
        elif kind == ENeuronType.kGauss:
            head = "\t\treturn (exp(-input*input)*"
        elif kind == ENeuronType.kSoftmax:
            mates = " + ".join(
                f"exp(self.neuron{_named(neuron.GetInLayer(n))}())"
                for n in range(len(neuron._layer))
            )
            head = f"\t\treturn (exp(input) / ({mates}) * "
        else:
            return "\t\treturn 0.\n"
        return head + f"{norm[0]})+{norm[1]}\n"


class _Writer:
    """A file's lines, gathered so that the three exports read as what they write."""

    def __init__(self, filename: str) -> None:
        self.filename = filename
        self._lines: list[str] = []

    def write(self, text: str) -> None:
        """A run of lines, as given."""
        self._lines.append(text)

    def line(self, text: str) -> None:
        """One line, with the newline ROOT's ``std::endl`` puts after it."""
        self._lines.append(text + "\n")

    def close(self) -> None:
        """Write the file out."""
        with open(self.filename, "w", encoding="utf-8") as written:
            written.write("".join(self._lines))


def _sigmoid_file() -> None:
    """ROOT's ``sigmoid.f``, which an exported FORTRAN network calls for its logistic."""
    with open("sigmoid.f", "w", encoding="utf-8") as sigmoid:
        sigmoid.write("      double precision FUNCTION SIGMOID(X)\n")
        sigmoid.write(IMPLICIT)
        for line in (
            "      IF(X.GT.37.) THEN",
            "         SIGMOID = 1.",
            "      ELSE IF(X.LT.-709.) THEN",
            "         SIGMOID = 0.",
            "      ELSE",
            "         SIGMOID = 1./(1.+EXP(-X))",
            "      ENDIF",
            "      END",
        ):
            sigmoid.write(line + "\n")


def _named(thing: Any) -> str:
    """The name ROOT gives a neuron or a synapse in exported code: its address."""
    return hex(id(thing))


def _sentences(text: str) -> list[float]:
    """The numbers of a weights file, the comment lines passed over."""
    numbers: list[float] = []
    for line in text.splitlines():
        if line.startswith("#"):
            continue
        numbers.extend(float(piece) for piece in line.split())
    return numbers
