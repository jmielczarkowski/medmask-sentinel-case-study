from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

import numpy as np
from PIL import Image


@dataclass
class DeepModelMetadata:
    version: str
    architecture: str
    backbone_pretraining: str
    kvasir_training_split_only: bool
    seed: int
    image_size: int
    epochs: int
    probability_threshold: float
    calibration_mean_dice: float
    parameter_count: int
    trainable_parameter_count: int = 0
    training_recipe: str = "classifier-head-only"


class LRASPPSecondOpinion:
    """Torchvision LR-ASPP with ImageNet-pretrained MobileNetV3 backbone.

    Torch is imported lazily so the cached demo and classical fallback retain
    their dependency-free startup path.
    """

    def __init__(self, model: object, metadata: DeepModelMetadata):
        self.model = model
        self.metadata = metadata
        self.version = metadata.version

    @staticmethod
    def _torch():
        try:
            import torch
            import torchvision
        except ImportError as error:
            raise RuntimeError("Deep second opinion requires the optional PyTorch/Torchvision environment") from error
        return torch, torchvision

    @classmethod
    def create(cls, seed: int, image_size: int, domain_adapt: bool = False) -> "LRASPPSecondOpinion":
        torch, torchvision = cls._torch()
        torch.manual_seed(seed)
        model = torchvision.models.segmentation.lraspp_mobilenet_v3_large(
            weights=None,
            weights_backbone=torchvision.models.MobileNet_V3_Large_Weights.IMAGENET1K_V1,
            num_classes=1,
        )
        for parameter in model.backbone.parameters():
            parameter.requires_grad = False
        if domain_adapt:
            for name, module in model.backbone.named_children():
                if int(name) >= 13:
                    for parameter in module.parameters():
                        parameter.requires_grad = True
        metadata = DeepModelMetadata(
            version="lraspp-mobilenetv3-imagenet-kvasir-domain-adapt/1.1" if domain_adapt else "lraspp-mobilenetv3-imagenet-kvasir/1.0",
            architecture="LR-ASPP MobileNetV3-Large",
            backbone_pretraining="ImageNet-1K only; no Kvasir-SEG references in downloaded weights",
            kvasir_training_split_only=True,
            seed=seed,
            image_size=image_size,
            epochs=0,
            probability_threshold=0.5,
            calibration_mean_dice=0.0,
            parameter_count=sum(parameter.numel() for parameter in model.parameters()),
            trainable_parameter_count=sum(parameter.numel() for parameter in model.parameters() if parameter.requires_grad),
            training_recipe="classifier-plus-last-four-backbone-blocks;color-and-flip-augmentation" if domain_adapt else "classifier-head-only",
        )
        return cls(model, metadata)

    @staticmethod
    def _tensor(image: np.ndarray):
        torch, _ = LRASPPSecondOpinion._torch()
        value = torch.from_numpy(image.copy()).permute(2, 0, 1).float() / 255.0
        mean = torch.tensor([0.485, 0.456, 0.406])[:, None, None]
        std = torch.tensor([0.229, 0.224, 0.225])[:, None, None]
        return (value - mean) / std

    def predict_probability_batch(self, images: list[np.ndarray], batch_size: int = 16) -> list[np.ndarray]:
        torch, _ = self._torch()
        self.model.eval()
        outputs: list[np.ndarray] = []
        with torch.inference_mode():
            for start in range(0, len(images), batch_size):
                batch = torch.stack([self._tensor(image) for image in images[start : start + batch_size]])
                probabilities = torch.sigmoid(self.model(batch)["out"]).squeeze(1).cpu().numpy()
                outputs.extend(probabilities)
        return outputs

    def predict(self, image: np.ndarray) -> tuple[np.ndarray, float]:
        probability = self.predict_probability_batch([image], batch_size=1)[0]
        mask = probability >= self.metadata.probability_threshold
        confidence = float(np.mean(np.abs(probability - 0.5)) * 2)
        return mask, confidence

    def save(self, path: Path) -> None:
        torch, _ = self._torch()
        path.parent.mkdir(parents=True, exist_ok=True)
        torch.save({"state_dict": self.model.state_dict(), "metadata": asdict(self.metadata)}, path)
        path.with_suffix(".json").write_text(json.dumps(asdict(self.metadata), indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "LRASPPSecondOpinion":
        torch, torchvision = cls._torch()
        payload = torch.load(path, map_location="cpu", weights_only=True)
        metadata = DeepModelMetadata(**payload["metadata"])
        model = torchvision.models.segmentation.lraspp_mobilenet_v3_large(
            weights=None,
            weights_backbone=None,
            num_classes=1,
        )
        model.load_state_dict(payload["state_dict"])
        return cls(model, metadata)


def _mean_dice(probabilities: Iterable[np.ndarray], references: Iterable[np.ndarray], threshold: float) -> float:
    scores = []
    for probability, reference in zip(probabilities, references):
        prediction = probability >= threshold
        denominator = int(prediction.sum()) + int(reference.sum())
        scores.append(1.0 if denominator == 0 else float(2 * np.logical_and(prediction, reference).sum() / denominator))
    return float(np.mean(scores))


def train_lraspp(
    train_samples: list[tuple[str, np.ndarray, np.ndarray]],
    calibration_samples: list[tuple[str, np.ndarray, np.ndarray]],
    seed: int,
    epochs: int = 6,
    domain_adapt: bool = True,
) -> LRASPPSecondOpinion:
    torch, _ = LRASPPSecondOpinion._torch()
    torch.set_num_threads(min(16, max(1, torch.get_num_threads())))
    model_wrapper = LRASPPSecondOpinion.create(seed, train_samples[0][1].shape[0], domain_adapt=domain_adapt)
    model = model_wrapper.model
    parameter_groups = [{"params": model.classifier.parameters(), "lr": 2e-3}]
    backbone_parameters = [parameter for parameter in model.backbone.parameters() if parameter.requires_grad]
    if backbone_parameters:
        parameter_groups.append({"params": backbone_parameters, "lr": 2e-4})
    optimizer = torch.optim.AdamW(parameter_groups, weight_decay=1e-4)
    rng = np.random.default_rng(seed)
    best_state = None
    best_dice = -1.0
    best_threshold = 0.5
    batch_size = 12
    for epoch in range(epochs):
        model.train()
        order = rng.permutation(len(train_samples))
        losses: list[float] = []
        for start in range(0, len(order), batch_size):
            indexes = order[start : start + batch_size]
            images = []
            masks = []
            for index in indexes:
                _, image, mask = train_samples[int(index)]
                if rng.random() < 0.5:
                    image, mask = np.flip(image, axis=1).copy(), np.flip(mask, axis=1).copy()
                if rng.random() < 0.5:
                    image, mask = np.flip(image, axis=0).copy(), np.flip(mask, axis=0).copy()
                if domain_adapt:
                    brightness = rng.uniform(0.88, 1.12)
                    contrast = rng.uniform(0.88, 1.12)
                    image_float = image.astype(np.float32)
                    channel_mean = image_float.mean(axis=(0, 1), keepdims=True)
                    image = np.clip((image_float - channel_mean) * contrast + channel_mean, 0, 255)
                    image = np.clip(image * brightness, 0, 255).astype(np.uint8)
                images.append(LRASPPSecondOpinion._tensor(image))
                masks.append(torch.from_numpy(mask.copy()).float())
            x = torch.stack(images)
            y = torch.stack(masks)[:, None]
            logits = model(x)["out"]
            probability = torch.sigmoid(logits)
            positive_weight = torch.clamp((1 - y.mean()) / torch.clamp(y.mean(), min=1e-4), 1.0, 8.0)
            bce = torch.nn.functional.binary_cross_entropy_with_logits(logits, y, pos_weight=positive_weight)
            intersection = (probability * y).sum(dim=(1, 2, 3))
            dice_loss = 1 - ((2 * intersection + 1) / (probability.sum(dim=(1, 2, 3)) + y.sum(dim=(1, 2, 3)) + 1)).mean()
            loss = 0.45 * bce + 0.55 * dice_loss
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            losses.append(float(loss.detach()))
        calibration_probabilities = model_wrapper.predict_probability_batch([image for _, image, _ in calibration_samples])
        thresholds = np.linspace(0.25, 0.75, 21)
        scored = [(_mean_dice(calibration_probabilities, [mask for _, _, mask in calibration_samples], float(threshold)), float(threshold)) for threshold in thresholds]
        calibration_dice, threshold = max(scored)
        print(f"epoch={epoch + 1}/{epochs} loss={np.mean(losses):.4f} calibration_dice={calibration_dice:.4f} threshold={threshold:.2f}")
        if calibration_dice > best_dice:
            best_dice = calibration_dice
            best_threshold = threshold
            best_state = {key: value.detach().cpu().clone() for key, value in model.state_dict().items()}
    if best_state is None:
        raise RuntimeError("Training did not produce a checkpoint")
    model.load_state_dict(best_state)
    model_wrapper.metadata.epochs = epochs
    model_wrapper.metadata.probability_threshold = best_threshold
    model_wrapper.metadata.calibration_mean_dice = best_dice
    return model_wrapper
